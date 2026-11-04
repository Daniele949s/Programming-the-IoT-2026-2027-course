cmake_minimum_required(VERSION 3.10)
project(sensor)

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(cpprestsdk_DIR /usr/lib/${CMAKE_LIBRARY_ARCHITECTURE}/cmake/)
find_package(cpprestsdk REQUIRED)
find_package(OpenSSL REQUIRED)
find_package(Threads REQUIRED)

add_executable(sensor main.cpp ultrasonic.cpp)

target_link_libraries(sensor PRIVATE 
    cpprestsdk::cpprest 
    wiringPi 
    boost_system 
    OpenSSL::SSL 
    OpenSSL::Crypto 
    Threads::Threads
)
