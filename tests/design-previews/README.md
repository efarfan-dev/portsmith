# The preview relay

Portsmith's look is part of the app now: it lives in `src/mission_control_next/frontend/look/` and every page loads it. You do not need anything in this folder to run or change the app.

This folder holds an optional relay that sits in front of a running app and adds a few extras for working on the look:

- an open page reloads by itself a few seconds after a look file changes
- saved earlier states of a run can be shown again (`?replay=<name>`), with actions switched off
- a clear "Portsmith is not running" page while the app is down
- the on-device voice and the weather panel in the chat, when their private files are present

## Start it

With the app running (see the README in the folder above), in a second terminal from the folder above:

```sh
python3 tests/design-previews/app_proxy.py --port 8767 --app 8766
```

Open **http://127.0.0.1:8767/**. `--app` is the port the app is running on; `--port` is the port for this view.

## Private working files

The voice model, the speech cache, the saved replays and the weather place are not part of this folder. Set `PORTSMITH_DEV_DATA` to the folder that holds them; without it the relay looks in a `.local` folder beside the app, which git ignores and which simply starts empty. Everything works without them: there is just no voice, no weather and no replays. The weather panel contacts an outside weather service, which is one reason it stays in this relay and is not part of the app.
