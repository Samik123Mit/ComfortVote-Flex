# Known limitations

1. **Simulation only.** No measured room, no hardware, no real utility. The confidence ranges cover luck in the simulation, not mistakes in the model.
2. **The simulator and the controller share an idea of comfort** (a preferred temperature with a tolerance). The numbers differ, the shape does not. Real people will fit less neatly, so expect a smaller gain.
3. **Discomfort is more frequent but also deeper to judge:** more people are comfortable than at fixed 24°C, yet total discomfort degree-hours are about 4% higher, mostly from rooms that were empty and hot when people came back.
4. **Hour-long grid events are weak:** 76% of the promise on average and 25% in the worst of 30. Offer 15 to 30 minutes.
5. **Grid events do not save energy.** Most of what is given up is used in the next hour.
6. **Outdoor weather is assumed known** during an event. A real forecast will be worse.
7. **The plan search is good, not perfect:** on 25 small random problems it cost under 5% more than the true best on average, 39% more in the worst case.
8. **Mornings are uncomfortable** in every strategy, because rooms start hot at 9:00. Pre-cooling before opening is not built.
9. **Cold climates:** heating is not controlled. Shimla gets worse.
10. **Infrared is one-way.** The design uses the power meter to confirm that an AC obeyed. That check is not built.
11. **One AC health reference per day.** A filter that is already dirty at 9:00 looks normal. A real site needs a commissioning reference.
12. **Demo security:** one presenter token per session, sessions in memory, a phone is recognised by a browser code that a determined person can reset.
13. **MQTT was tested on one computer** without usernames or encryption.
14. Speed was checked with software rendering in an automated browser, not on a range of real laptops. The app lowers its own quality when frames are slow, and has a 2D plan.
15. **Browser preview:** it opens with a recorded grid event and switches to the live engine once about 10 MB has loaded. Where that download is blocked it stays a recording. Use the server version for judging.
