#!/bin/bash
# Copies the code to the Linux computer, plays a game there, and brings back the recording and a summary. scripts/play.sh HOST GAME SECONDS [options]
set -e; cd "$(dirname "$0")/.."; H=$1; G=$2; S=$3; shift 3
rsync -a --exclude target --exclude runs --exclude media --exclude .git --exclude dist --exclude private --exclude 'ears/.venv' ./ "$H:Projects/noground/"
ssh "$H" "cd ~/Projects/noground; . ~/.cargo/env; cargo build --release 2>&1 | grep -E '^error'; $QUIET python3 scripts/game.py $G $S $* > /dev/null"
mkdir -p runs/lx; rsync -a --delete "$H:Projects/noground/runs/game-$G" runs/lx/
python3 - runs/lx/game-$G/log.jsonl <<'P'
import json,sys
b=''
for l in open(sys.argv[1]):
    d=json.loads(l); e=d['e']
    if 'delta' in e: b+=e['delta']; continue
    if b: print(d['t'],'MODEL',repr(b)[:330]); b=''
    if 'send' in e: print(d['t'],'SEND',repr(e['send'].split('Never finish.')[-1])[:230])
    elif 'summary' in e: print({k:v for k,v in e['summary'].items() if k!='cached'})
P
ffmpeg -v error -y -i runs/lx/game-$G/video.mkv -vf "fps=1/$(( (${S%.*}+19)/20 )),crop=1600:800:0:100,scale=480:-1,tile=4x5" -frames:v 1 runs/lx/$G.jpg
