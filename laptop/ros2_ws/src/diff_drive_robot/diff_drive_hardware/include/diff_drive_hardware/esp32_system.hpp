#pragma once
#include <array>
#include <atomic>
#include <chrono>
#include <mutex>
#include <thread>
#include "hardware_interface/system_interface.hpp"
#include "rclcpp/rclcpp.hpp"
#include "realtime_tools/realtime_publisher.hpp"
#include "sensor_msgs/msg/joint_state.hpp"
#include "geometry_msgs/msg/vector3_stamped.hpp"

namespace diff_drive_hardware {
class Esp32System : public hardware_interface::SystemInterface {
 public:
  ~Esp32System() override;
  hardware_interface::CallbackReturn on_init(const hardware_interface::HardwareInfo &) override;
  std::vector<hardware_interface::StateInterface> export_state_interfaces() override;
  std::vector<hardware_interface::CommandInterface> export_command_interfaces() override;
  hardware_interface::CallbackReturn on_configure(const rclcpp_lifecycle::State &) override;
  hardware_interface::CallbackReturn on_activate(const rclcpp_lifecycle::State &) override;
  hardware_interface::CallbackReturn on_deactivate(const rclcpp_lifecycle::State &) override;
  hardware_interface::CallbackReturn on_error(const rclcpp_lifecycle::State &) override;
  hardware_interface::CallbackReturn on_shutdown(const rclcpp_lifecycle::State &) override;
  hardware_interface::return_type read(const rclcpp::Time &, const rclcpp::Duration &) override;
  hardware_interface::return_type write(const rclcpp::Time &, const rclcpp::Duration &) override;
 private:
  void stop();
  void stop_feedback();
  void copy_feedback();
  bool fresh() const;
  std::array<double,2> position_{}, velocity_{}, command_{};
  rclcpp::Context::SharedPtr hardware_context_;
  rclcpp::Node::SharedPtr node_;
  rclcpp::Subscription<sensor_msgs::msg::JointState>::SharedPtr sub_;
  rclcpp::Publisher<geometry_msgs::msg::Vector3Stamped>::SharedPtr pub_;
  std::unique_ptr<realtime_tools::RealtimePublisher<geometry_msgs::msg::Vector3Stamped>> realtime_pub_;
  std::unique_ptr<rclcpp::executors::SingleThreadedExecutor> executor_;
  std::thread feedback_thread_;
  std::atomic<bool> feedback_running_{false};
  std::atomic<uint64_t> feedback_packets_{0}, rejected_age_{0}, rejected_data_{0};
  std::atomic<int64_t> last_packet_ns_{0}, last_spin_ns_{0};
  std::atomic<double> last_header_age_{0};
  std::mutex feedback_mutex_;
  std::array<double,2> feedback_position_{}, feedback_velocity_{};
  std::chrono::steady_clock::time_point feedback_received_{}, read_started_{};
  bool feedback_received_once_{false};
  std::chrono::steady_clock::time_point received_{};
  bool received_once_{false}, active_{false};
  double timeout_{0.3}, max_speed_{3.5};
};
}
