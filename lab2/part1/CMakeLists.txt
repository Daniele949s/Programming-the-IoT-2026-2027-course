cmake_minimum_required(VERSION 3.10)
project(main)

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Trova i pacchetti necessari
set(cpprestsdk_DIR /usr/lib/${CMAKE_LIBRARY_ARCHITECTURE}/cmake/)
find_package(cpprestsdk REQUIRED)
find_package(OpenSSL REQUIRED)
find_package(Threads REQUIRED)

add_executable(main main.cpp metronome.cpp)

# Collega tutte le librerie richieste (incluso OpenSSL e Threads)
target_link_libraries(main PRIVATE 
    cpprestsdk::cpprest 
    wiringPi 
    boost_system 
    OpenSSL::SSL 
    OpenSSL::Crypto 
    Threads::Threads
)