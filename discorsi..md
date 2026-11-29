### DISCORSI PRESENTAZIONE

## Pippo
1. The first part we want to show is the Discovery phase.
Initially all the tabs like Things, Services and Relationships are empty, also in the IDE is impossible to use any services or relationships yet.
Gradually, when the edge starts to receive Atlas tweets, all the tabs begin to be automatically fullfilled with the Things that are detected with its Services and Relationships.
All of that can be now used in the IDE to compose new application.

2. Now we will show how a simple app composition does work.
We can both use single service block or entire relationships block to develop the app faster.
In this phase we develop a simple application that turn on the red led if the sensed distance is lower than 10 cm.
We saved locally the application, the .iot extension is automatically added.
Now we can see both hardware response and IDE output while the application is running.

## DUCA(PELLI)
3. In this clip we want to show how dynamic the IDE and the filesystem management is. Once the application is saved it is available from the Apps tab, ready to be activated, edited or deleted. Editing the application from the IDE, like changing a value in a block, or adding new ones brings immediate changes to the App.
After the changes it will be enough to save and go back to the Apps tab and activate it. It the clip it is clear that the threshold actually changed from 10 to 5 cm.

4. Now we will show how an App can be deleted and the complete life-cycle of a running App.
We created a demo App which emulates a distance sensor linked to a traffic semaphore. The app was built using Sensor, Actuator, Logic and Loop blocks. Based on the distance sensed by the sensor the semaphore changes color. In the dashboard it is also possible to see the sensed distance and the real-time color of the semaphore.

5. The last clip shows what happens to discovered services when the device disappears, or in our case when Atlas is stopped on the Raspberry.
The edge lo longer receives tweets and first the device is shown as offline and then all services and relatioships linked to that device disappear from the dashboard, meaning the device is not part of the Smart Space anymore and its services are not avaliable anymore. 