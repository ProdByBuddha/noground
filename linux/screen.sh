#!/bin/bash
# linux/screen.sh start|stop   A private virtual screen on display :77, inside a container. It never touches the real desktop.
case "$1" in
start) docker run -d --rm --name noground-screen --ipc=host -v /tmp/.X11-unix:/tmp/.X11-unix noground-desktop sh -c 'Xvfb :77 -screen 0 1600x900x24 -ac +extension XTEST & sleep 1; exec env DISPLAY=:77 openbox' ;;
stop) docker stop noground-screen ;;
esac
