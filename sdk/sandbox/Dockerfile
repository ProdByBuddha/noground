# A small desktop sandbox for trying and testing noground: X11 (Xvfb), a window manager and Google Chrome.
# docker build -t noground-sandbox sdk/sandbox && docker run -d --name ngbox --shm-size=1g noground-sandbox
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive DISPLAY=:1
RUN apt-get update && apt-get install -y --no-install-recommends xvfb openbox x11-utils xdotool ca-certificates curl python3 fonts-dejavu-core \
 && curl -fsSL -o /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
 && apt-get install -y --no-install-recommends /tmp/chrome.deb && rm -rf /tmp/chrome.deb /var/lib/apt/lists/*
RUN useradd -m user
USER user
WORKDIR /home/user
CMD ["sh", "-c", "Xvfb $DISPLAY -screen 0 1280x800x24 -ac +extension XTEST & sleep 1; openbox & exec sleep infinity"]
