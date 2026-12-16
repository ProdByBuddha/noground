FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends xvfb openbox xterm x11-utils xauth ffmpeg fonts-dejavu fonts-liberation fonts-noto-color-emoji kolourpaint gnome-calculator mousepad pcmanfm tint2 python3 python3-tk imagemagick ca-certificates curl dbus-x11 x11vnc libxtst6 epiphany-browser xdotool && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1001 ng
USER ng
WORKDIR /home/ng
