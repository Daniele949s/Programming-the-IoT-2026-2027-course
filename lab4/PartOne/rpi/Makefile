CXX = g++
CXXFLAGS = -Wall -Wextra -O2 -std=c++14
LIBS = -lcpprest -lwiringPi -lboost_system -lssl -lcrypto -lpthread

TARGET = sensor
OBJS = main.o ultrasonic.o semaphore.o

all: $(TARGET)

$(TARGET): $(OBJS)
	$(CXX) $(CXXFLAGS) -o $(TARGET) $(OBJS) $(LIBS)

%.o: %.cpp
	$(CXX) $(CXXFLAGS) -c $< -o $@

clean:
	rm -f $(OBJS) $(TARGET)

.PHONY: all clean
