# UpBox

UpBox is an open-source, buildable-by-others controller box that powers and drives the accessories of one astronomy rig over a single USB link to the host.

## Language

**UpBox**:
The single main box mounted on one rig, connected to the host by one USB link, with every accessory cabled to it.
_Avoid_: Power box, hub, controller

**Rig**:
One telescope setup with its mount, imaging train and accessories. Each rig has exactly one UpBox.
_Avoid_: Scope, setup, observatory

**Host**:
The computer on the rig that the UpBox connects to over USB and that runs drivers or the control app.
_Avoid_: PC, client, mini-PC

**Camera Power Port**:
A switched 12V output that powers the imaging camera and its cooler. UpBox never controls the camera itself.
_Avoid_: Camera control, camera port
