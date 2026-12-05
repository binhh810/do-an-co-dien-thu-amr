// Isolated ROS domain only. No real motor endpoints are reachable.
#include <atomic>
#include <chrono>
#include <cmath>
#include <iostream>
#include <cstdlib>
#include <thread>
#include "diff_drive_hardware/esp32_system.hpp"
using namespace std::chrono_literals;
int main(int argc, char **argv) {
  const char *domain=std::getenv("ROS_DOMAIN_ID");
  if(!domain || std::string(domain)!="77") {
    std::cerr<<"Refusing to publish synthetic encoders outside isolated ROS_DOMAIN_ID=77"<<std::endl; return 2;
  }
  rclcpp::init(argc, argv);
  const bool split_domain=argc>1 && std::string(argv[1])=="--split-domain";
  std::shared_ptr<rclcpp::Context> peer_context;
  rclcpp::NodeOptions peer_options;
  if(split_domain) {
    peer_context=std::make_shared<rclcpp::Context>();
    rclcpp::InitOptions init;init.set_domain_id(78);peer_context->init(0,nullptr,init);
    peer_options.context(peer_context);
  }
  auto peer=std::make_shared<rclcpp::Node>("fake_wheel_peer",peer_options);
  auto pub=peer->create_publisher<sensor_msgs::msg::JointState>("/esp32/wheel_states",rclcpp::SensorDataQoS());
  std::atomic<bool> publish_feedback{true}, running{true};
  std::atomic<int> bad_feedback{0};
  std::atomic<double> last_command{99}, last_right_command{99};
  auto sub=peer->create_subscription<geometry_msgs::msg::Vector3Stamped>("/esp32/wheel_command",rclcpp::SensorDataQoS(),
    [&](geometry_msgs::msg::Vector3Stamped::ConstSharedPtr m){last_command=m->vector.x;last_right_command=m->vector.y;});
  auto timer=peer->create_wall_timer(20ms,[&] {
    if(!publish_feedback) return;
    sensor_msgs::msg::JointState m; m.header.stamp=peer->now();
    m.name={"left_wheel_joint","right_wheel_joint"};m.position={0,0};m.velocity={0,0};
    if(bad_feedback==1) m.header.stamp=peer->now()-rclcpp::Duration(1s);
    if(bad_feedback==2) m.header.stamp=peer->now()+rclcpp::Duration(1s);
    if(bad_feedback==3) m.velocity.clear();
    pub->publish(m);
  });
  rclcpp::ExecutorOptions peer_executor_options;
  if(peer_context) peer_executor_options.context=peer_context;
  rclcpp::executors::SingleThreadedExecutor executor(peer_executor_options);executor.add_node(peer);
  std::thread worker([&]{while(running && rclcpp::ok()) executor.spin_once(20ms);});
  bool pass=true;
  auto check=[&](bool good,const char *label){std::cout<<(good?"PASS ":"FAIL ")<<label<<std::endl;pass &= good;};
  {
    diff_drive_hardware::Esp32System hw;
    hardware_interface::HardwareInfo info;info.name="FeedbackTest";info.type="system";
    info.hardware_parameters={{"feedback_timeout","0.3"},{"max_wheel_speed","1.0"}};
    for(const auto &name:{"left_wheel_joint","right_wheel_joint"}) {
      hardware_interface::ComponentInfo joint;joint.name=name;joint.type="joint";
      hardware_interface::InterfaceInfo p,v;p.name="position";v.name="velocity";
      joint.state_interfaces={p,v};joint.command_interfaces={v};info.joints.push_back(joint);
    }
    if(split_domain) info.hardware_parameters["mcu_domain_id"]="78";
    check(hw.on_init(info)==hardware_interface::CallbackReturn::SUCCESS,"hardware init");
    auto command=hw.export_command_interfaces();
    rclcpp_lifecycle::State state;
    check(hw.on_configure(state)==hardware_interface::CallbackReturn::SUCCESS,"configure");
    check(hw.on_activate(state)==hardware_interface::CallbackReturn::SUCCESS,"activate with live encoder");
    check(command[0].set_value(.5) && command[1].set_value(0.0),"set velocity commands");
    for(int i=0;i<20;i++){hw.read(peer->now(),rclcpp::Duration(20ms));hw.write(peer->now(),rclcpp::Duration(20ms));std::this_thread::sleep_for(20ms);}
    check(last_command.load()==.5,"normal command is delivered");
    if(split_domain) {
      // Public graph churn in domain77 must not interrupt the private domain78
      // feedback path. All endpoints are synthetic, on localhost only.
      std::atomic<bool> churn_done{false};
      std::thread churn([&] {
        for(int round=0;round<4;round++) {
          std::vector<rclcpp::Node::SharedPtr> nodes;
          std::vector<rclcpp::Publisher<sensor_msgs::msg::JointState>::SharedPtr> pubs;
          for(int index=0;index<4;index++) {
            auto node=std::make_shared<rclcpp::Node>("public_churn_"+std::to_string(round)+"_"+std::to_string(index));
            for(int topic=0;topic<4;topic++) pubs.push_back(node->create_publisher<sensor_msgs::msg::JointState>("public_churn_"+std::to_string(topic),10));
            nodes.push_back(node);
          }
          std::this_thread::sleep_for(40ms);
        }
        churn_done=true;
      });
      bool feedback_ok=true;
      while(!churn_done) {
        feedback_ok &= hw.read(peer->now(),rclcpp::Duration(20ms))==hardware_interface::return_type::OK;
        feedback_ok &= hw.write(peer->now(),rclcpp::Duration(20ms))==hardware_interface::return_type::OK;
        std::this_thread::sleep_for(20ms);
      }
      churn.join();check(feedback_ok,"public domain discovery churn preserves private encoder feedback");
    }
    auto verify_pair=[&](double left,double right,double expected_left,double expected_right,const char *label) {
      (void)command[0].set_value(left);(void)command[1].set_value(right);
      for(int i=0;i<10;i++){hw.read(peer->now(),rclcpp::Duration(20ms));hw.write(peer->now(),rclcpp::Duration(20ms));std::this_thread::sleep_for(20ms);}
      check(std::abs(last_command.load()-expected_left)<1e-9 && std::abs(last_right_command.load()-expected_right)<1e-9,label);
    };
    verify_pair(2,1,1,.5,"forward wheel saturation preserves curvature");
    verify_pair(-1,-2,-.5,-1,"reverse wheel saturation preserves curvature");
    verify_pair(2,-2,1,-1,"in-place turn saturates symmetrically");
    verify_pair(.5,-.3,.5,-.3,"in-range wheel pair remains unchanged");
    (void)command[0].set_value(.5);(void)command[1].set_value(0.0);
    hw.read(peer->now(),rclcpp::Duration(20ms));
    std::this_thread::sleep_for(400ms);  // Controller update stalls, encoder remains live.
    auto rc=hw.write(peer->now(),rclcpp::Duration(20ms));std::this_thread::sleep_for(80ms);
    check(rc==hardware_interface::return_type::OK,"live encoder survives 400 ms controller stall");
    check(last_command.load()==0,"delayed cycle sends zero instead of restamped old motion");
    hw.read(peer->now(),rclcpp::Duration(20ms));hw.write(peer->now(),rclcpp::Duration(20ms));std::this_thread::sleep_for(80ms);
    check(last_command.load()==.5,"normal next cycle can resume");
    publish_feedback=false;std::this_thread::sleep_for(450ms);
    check(hw.read(peer->now(),rclcpp::Duration(20ms))==hardware_interface::return_type::ERROR,"actual encoder loss still trips unchanged 0.3 s timeout");
    std::this_thread::sleep_for(80ms);check(last_command.load()==0,"encoder loss sends zero");
    hw.on_deactivate(state);
    publish_feedback=true;
    check(hw.on_configure(state)==hardware_interface::CallbackReturn::SUCCESS,"reconfigure after encoder loss");
    check(hw.on_activate(state)==hardware_interface::CallbackReturn::SUCCESS,"reactivate with new hardware ROS context");
    hw.on_deactivate(state);
    for(int mode=1;mode<=3;mode++) {
      bad_feedback=0;
      check(hw.on_configure(state)==hardware_interface::CallbackReturn::SUCCESS,"configure rejection scenario");
      check(hw.on_activate(state)==hardware_interface::CallbackReturn::SUCCESS,"activate rejection scenario");
      bad_feedback=mode; std::this_thread::sleep_for(450ms);
      check(hw.read(peer->now(),rclcpp::Duration(20ms))==hardware_interface::return_type::ERROR,
        mode==1?"stale timestamps cannot keep hardware alive":mode==2?"future timestamps cannot keep hardware alive":"malformed encoder cannot keep hardware alive");
      hw.on_deactivate(state);
    }
  }
  running=false;executor.cancel();worker.join();peer.reset();
  if(peer_context && peer_context->is_valid()) peer_context->shutdown("Test complete");
  rclcpp::shutdown();
  return pass?0:1;
}
