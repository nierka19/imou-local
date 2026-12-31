# Imou Local

Experimental Home Assistant integration for Imou Cruiser Dual 6MP.
Uses a local event stream and RTSP, without an Imou cloud account.

## Features

- Human and vehicle detection for fixed, PT and both lenses.
- Event connection diagnostic sensor.
- Spotlight on/off, short siren test/stop and four PTZ buttons.
- Two on-demand RTSP streams, using the secondary stream to reduce load.

## Installation and upgrades

Add this repository as a custom integration repository in HACS or Marketplace.
Download the version, check HA configuration and restart Home Assistant.
For an upgrade from 0.1.0, back up the existing integration folder first,
keep the existing configuration entry (do not remove it), then download the
new version. The existing detection sensor unique IDs remain unchanged.

For a new installation, add Imou Local in Devices & services and enter your
camera's local private IPv4 address and local camera password.

## Limitations and testing

Version 0.2.0 is experimental. LED on/off, siren on/off and PTZ left commands
have been tested at protocol level on the target model. The remaining PTZ
directions, camera stream mapping, HA snapshot and full HA setup need live
testing. The connection sensor indicates event subscription health only.
RTSP channel mapping is provisional. Keep ONVIF until both streams are verified.
No authoritative on/off state is exposed for the spotlight or siren.

The siren and PTZ buttons attempt to send a stop command even if the start
response is lost. If a stop is not acknowledged, stop it manually with Imou
Life. Keep camera and RTSP credentials private and never expose camera ports
to the Internet. This is a community project, not affiliated with Imou.

Offline tests (no camera or Home Assistant required):

    python -m unittest discover -s tests -v
