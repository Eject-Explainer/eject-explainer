# Eject Explainer

**Your USB drive is busy. See what is using it.**

![Downloads](https://img.shields.io/github/downloads/eject-explainer/eject-explainer/total)
![Latest release](https://img.shields.io/github/v/release/eject-explainer/eject-explainer)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

![Demo: the app finds the program holding a drive, closes it and ejects](https://eject-explainer.github.io/media/demo-busy.gif)

*Recorded in demo mode with a simulated drive.*

[Download](https://github.com/eject-explainer/eject-explainer/releases/latest) ·
[Website](https://eject-explainer.github.io) ·
[User guide](https://eject-explainer.github.io/guide/) ·
[Changelog](CHANGELOG.md)

## Features
- Names the program blocking the eject, with advice for each
- Closes programs politely, never by force
- Automatic retry, activity history, saved reports
- Light and dark themes, keyboard shortcuts
- System tray icon with eject from the menu, and start with Windows
- Per-user installer and portable zip, with update checks

## From source (Windows 10/11, Python 3.10+)
    run.cmd              start the app
    run.cmd --demo busy  simulate a busy drive
    build.cmd            build installer and zip (needs NSIS)

## How it works
1. Asks Windows to eject the device (`CM_Request_Device_EjectW`).
2. If refused, reads Kernel-PnP event 225 from the System log, which names the process.
3. "Close program" sends a normal close request.

Ejecting removes the whole device, including its other partitions.

## Privacy
No usage data is collected. The installed app asks GitHub for the latest release at start
(turn it off in the Help menu).

## More
[Security](SECURITY.md)

The Windhawk mod "Better Eject Dialog" by Ender also uses the event 225 approach.
This project is written separately. MIT License.
