"""The kitchen scale: its live weight in the food entry sheet (ROADMAP "A kitchen scale that fills in the grams").

* :mod:`app.scale.ws`: a small WebSocket client for a device on the home network.
* :mod:`app.scale.hds`: the Half Decent Scale's Wi-Fi messages.
* :mod:`app.scale.esphome`: a home-made scale running ESPHome, read over its web server's events.
* :mod:`app.scale.hub`: one connection shared by everyone signed in, and taking turns.
* :mod:`app.scale.api`: ``/api/scale``.
"""
