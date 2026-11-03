cmake_minimum_required(VERSION 3.10)
project(lab4_ranging_sensor)

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)

add_executable(sensor main.cpp ultrasonic.cpp rpi_server.cpp)

target_link_libraries(sensor PRIVATE 
    wiringPi 
    Threads::Threads
)
