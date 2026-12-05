#include "diff_drive_hardware/esp32_system.hpp"
#include <algorithm>
#include <cmath>
#include <thread>
#include "hardware_interface/types/hardware_interface_type_values.hpp"
#include "pluginlib/class_list_macros.hpp"
namespace diff_drive_hardware {
using hardware_interface::CallbackReturn;
using hardware_interface::return_type;
Esp32System::~Esp32System() {
  stop_feedback();
}
void Esp32System::stop_feedback() {
  feedback_running_=false;
  if(executor_) executor_->cancel();
  if(feedback_thread_.joinable()) feedback_thread_.join();
  if(executor_ && node_) executor_->remove_node(node_);
  executor_.reset();
  sub_.reset();
  realtime_pub_.reset();
  pub_.reset();
  node_.reset();
  if(hardware_context_ && hardware_context_->is_valid()) hardware_context_->shutdown("Hardware interface stopped");
  hardware_context_.reset();
}
void Esp32System::copy_feedback() {
  std::unique_lock<std::mutex> lock(feedback_mutex_, std::try_to_lock);
  if(!lock.owns_lock()) return;
  position_=feedback_position_; velocity_=feedback_velocity_;
  received_=feedback_received_; received_once_=feedback_received_once_;
}
CallbackReturn Esp32System::on_init(const hardware_interface::HardwareInfo & info) {
  if (SystemInterface::on_init(info) != CallbackReturn::SUCCESS) return CallbackReturn::ERROR;
  if (info_.joints.size()!=2) return CallbackReturn::ERROR;
  for (const auto & j: info_.joints) {
    if(j.command_interfaces.size()!=1 || j.command_interfaces[0].name!="velocity" ||
       j.state_interfaces.size()!=2 || j.state_interfaces[0].name!="position" ||
       j.state_interfaces[1].name!="velocity") return CallbackReturn::ERROR;
  }
  try {
    timeout_=std::stod(info_.hardware_parameters.at("feedback_timeout"));
    max_speed_=std::stod(info_.hardware_parameters.at("max_wheel_speed"));
  } catch (const std::exception &) { return CallbackReturn::ERROR; }
  return std::isfinite(timeout_) && timeout_>0 && std::isfinite(max_speed_) && max_speed_>0
    ? CallbackReturn::SUCCESS : CallbackReturn::ERROR;
}
std::vector<hardware_interface::StateInterface> Esp32System::export_state_interfaces() {
  std::vector<hardware_interface::StateInterface> out;
  for(size_t i=0;i<2;i++) {
    out.emplace_back(info_.joints[i].name,"position",&position_[i]);
    out.emplace_back(info_.joints[i].name,"velocity",&velocity_[i]);
  } return out;
}
std::vector<hardware_interface::CommandInterface> Esp32System::export_command_interfaces() {
  std::vector<hardware_interface::CommandInterface> out;
  for(size_t i=0;i<2;i++) out.emplace_back(info_.joints[i].name,"velocity",&command_[i]);
  return out;
}
CallbackReturn Esp32System::on_configure(const rclcpp_lifecycle::State &) {
  stop_feedback();
  feedback_received_once_=false;
  feedback_packets_=0; rejected_age_=0; rejected_data_=0;
  last_packet_ns_=0; last_spin_ns_=0; last_header_age_=0;
  // A separate context gives hardware its own DDS participant. Creating
  // controller endpoints must not hold the participant used for encoders.
  hardware_context_=std::make_shared<rclcpp::Context>();
  rclcpp::InitOptions init_options;
  auto domain=info_.hardware_parameters.find("mcu_domain_id");
  if(domain!=info_.hardware_parameters.end()) init_options.set_domain_id(std::stoul(domain->second));
  hardware_context_->init(0,nullptr,init_options);
  rclcpp::NodeOptions node_options;
  node_options.context(hardware_context_).use_global_arguments(false).enable_rosout(false);
  node_=std::make_shared<rclcpp::Node>("esp32_wheel_interface",node_options);
  rclcpp::ExecutorOptions executor_options;
  executor_options.context=hardware_context_;
  executor_=std::make_unique<rclcpp::executors::SingleThreadedExecutor>(executor_options);
  pub_=node_->create_publisher<geometry_msgs::msg::Vector3Stamped>("/esp32/wheel_command",rclcpp::QoS(1).best_effort());
  realtime_pub_=std::make_unique<realtime_tools::RealtimePublisher<geometry_msgs::msg::Vector3Stamped>>(pub_);
  sub_=node_->create_subscription<sensor_msgs::msg::JointState>("/esp32/wheel_states",rclcpp::SensorDataQoS().keep_last(1),
    [this](sensor_msgs::msg::JointState::ConstSharedPtr m) {
      feedback_packets_.fetch_add(1,std::memory_order_relaxed);
      last_packet_ns_=std::chrono::steady_clock::now().time_since_epoch().count();
      const double age=(node_->now()-rclcpp::Time(m->header.stamp)).seconds();
      last_header_age_=age;
      if(age < -0.1 || age > timeout_) {++rejected_age_; return;}
      std::array<double,2> p,v;
      for(size_t i=0;i<2;i++) {
        auto it=std::find(m->name.begin(),m->name.end(),info_.joints[i].name);
        const auto idx=static_cast<size_t>(it-m->name.begin());
        if(it==m->name.end() || idx>=m->position.size() || idx>=m->velocity.size() ||
          !std::isfinite(m->position[idx]) || !std::isfinite(m->velocity[idx])) {++rejected_data_; return;}
        p[i]=m->position[idx]; v[i]=m->velocity[idx];
      }
      std::lock_guard<std::mutex> lock(feedback_mutex_);
      feedback_position_=p; feedback_velocity_=v;
      feedback_received_=std::chrono::steady_clock::now(); feedback_received_once_=true;
    });
  executor_->add_node(node_); received_once_=false;
  // Keep receiving feedback even if controller update or DDS publication stalls.
  feedback_running_=true;
  feedback_thread_=std::thread([this]() {
    try {
      while(feedback_running_ && rclcpp::ok(hardware_context_) && rclcpp::ok()) {
        last_spin_ns_=std::chrono::steady_clock::now().time_since_epoch().count();
        executor_->spin_once(std::chrono::milliseconds(50));
      }
    } catch(const std::exception & e) {
      // On context shutdown an in-flight wait can throw. Unexpected receiver
      // failures stop feedback, so the existing timeout still stops hardware.
      if(feedback_running_ && hardware_context_->is_valid())
        RCLCPP_ERROR(node_->get_logger(),"Encoder receiver stopped: %s",e.what());
      feedback_running_=false;
    }
  });
  return CallbackReturn::SUCCESS;
}
bool Esp32System::fresh() const {
  return received_once_ && std::chrono::duration<double>(std::chrono::steady_clock::now()-received_).count()<timeout_;
}
CallbackReturn Esp32System::on_activate(const rclcpp_lifecycle::State &) {
  command_.fill(0); stop();
  auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);
  while(rclcpp::ok() && std::chrono::steady_clock::now()<deadline) {
    copy_feedback();
    if(fresh()) {active_=true; return CallbackReturn::SUCCESS;}
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
  }
  RCLCPP_ERROR(node_->get_logger(),"No fresh encoder feedback. Start agent/ESP32 and check clock synchronization.");
  return CallbackReturn::ERROR;
}
void Esp32System::stop() {
  if(realtime_pub_) {
    geometry_msgs::msg::Vector3Stamped m; m.header.stamp=node_->now();
    // Never block the control loop behind DDS. If the worker is busy, the
    // ESP32's independent 250 ms watchdog stops commands that stop arriving.
    (void)realtime_pub_->try_publish(m);
  }
}
CallbackReturn Esp32System::on_deactivate(const rclcpp_lifecycle::State &) {
  active_=false; command_.fill(0); stop(); return CallbackReturn::SUCCESS;
}
CallbackReturn Esp32System::on_error(const rclcpp_lifecycle::State &) {
  active_=false; command_.fill(0); stop(); return CallbackReturn::SUCCESS;
}
CallbackReturn Esp32System::on_shutdown(const rclcpp_lifecycle::State &) {
  active_=false; command_.fill(0); stop(); return CallbackReturn::SUCCESS;
}
return_type Esp32System::read(const rclcpp::Time &, const rclcpp::Duration &) {
  read_started_=std::chrono::steady_clock::now();
  copy_feedback();
  if(active_ && !fresh()) {
    stop();
    const auto now=std::chrono::steady_clock::now();
    const double packet_gap=last_packet_ns_ ? std::chrono::duration<double>(now.time_since_epoch()-std::chrono::steady_clock::duration(last_packet_ns_.load())).count() : -1;
    const double spin_gap=last_spin_ns_ ? std::chrono::duration<double>(now.time_since_epoch()-std::chrono::steady_clock::duration(last_spin_ns_.load())).count() : -1;
    RCLCPP_ERROR(node_->get_logger(),
      "Encoder feedback timed out; hardware stopped. valid_gap=%.6f packet_gap=%.6f spin_gap=%.6f header_age=%.6f packets=%llu rejected_age=%llu rejected_data=%llu receiver_running=%d",
      std::chrono::duration<double>(now-received_).count(),packet_gap,spin_gap,last_header_age_.load(),
      static_cast<unsigned long long>(feedback_packets_.load()),static_cast<unsigned long long>(rejected_age_.load()),
      static_cast<unsigned long long>(rejected_data_.load()),int(feedback_running_.load()));
    return return_type::ERROR;
  }
  return return_type::OK;
}
return_type Esp32System::write(const rclcpp::Time &, const rclcpp::Duration &) {
  if(!active_) {stop(); return return_type::OK;}
  copy_feedback();
  if(!fresh() || !std::isfinite(command_[0]) || !std::isfinite(command_[1])) {stop(); return return_type::ERROR;}
  // A delayed controller update must not turn an old command into a newly
  // stamped motor command. Drop that cycle; firmware watchdog remains active.
  if(std::chrono::duration<double>(std::chrono::steady_clock::now()-read_started_).count()>0.1) {
    stop(); return return_type::OK;
  }
  geometry_msgs::msg::Vector3Stamped m; m.header.stamp=node_->now();
  // Scale both wheels together to preserve the requested turning radius.
  const double peak=std::max(std::abs(command_[0]),std::abs(command_[1]));
  const double scale=peak>max_speed_ ? max_speed_/peak : 1.0;
  m.vector.x=command_[0]*scale;
  m.vector.y=command_[1]*scale;
  // DDS publication may block even with best-effort/asynchronous settings.
  // The worker handles it; busy cycles drop their command instead of queuing
  // old motion. ESP32 also rejects messages older than 250 ms by their stamp.
  (void)realtime_pub_->try_publish(m); return return_type::OK;
}
}
PLUGINLIB_EXPORT_CLASS(diff_drive_hardware::Esp32System,hardware_interface::SystemInterface)
