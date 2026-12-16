"""What each clip shows. 'at' is seconds in that exact recording, so new recordings need new times. Boxes are parts of the 1600x900 screen."""
SCENES = {
 '2048': dict(run='2048-1216-040744', side=True, back=(251, 248, 239), wide=(536, 268, 1052, 784), tall=(536, 268, 1052, 784), scenes=[
   dict(at=(85.5, 87.4), head='Claude makes a 512 tile. It started like this.'),
   dict(at=(22.4, 28.9), head='First, spoken moves.'),
   dict(at=(34.15, 41.0), head='Then Claude plays alone.'),
   dict(at=(45.4, 50.9), head='Then faster.')],
   foot='The original open source 2048.'),
 'mail': dict(run='mail-1216-041513', side=True, back=(255, 255, 255), wide=(310, 100, 1075, 782), tall=(310, 40, 1075, 860), foot='A test page, not a real email account.', scenes=[
   dict(at=(45.3, 47.2), head='Written by voice. It started like this.'),
   dict(at=(29.0, 37.3), head='It writes what you ask for.'),
   dict(at=(40.05, 47.0), head='Change your mind.'),
   dict(at=(51.2, 55.9), head='It sends only when told.', wide=(310, 122, 1075, 860))]),
 'film': dict(run='film-1216-043457', wide=(0, 175, 1600, 883), tall=(420, 0, 1230, 900), credit='Film: Big Buck Bunny, (c) 2008 Blender Foundation, www.bigbuckbunny.org, CC BY 3.0', foot='Film: Big Buck Bunny, Blender Foundation, CC BY 3.0.', scenes=[
   dict(at=(38.6, 40.2), head='Found in 12 seconds. Here is the search.'),
   dict(at=(21.95, 42.2), head='Ask for a moment in a film.', hold=14)]),
 'diagram': dict(run='diagram-1216-043950', side=True, back=(255, 255, 255), wide=(385, 130, 1345, 830), tall=(385, 130, 1345, 830), foot='Drawn in Excalidraw.', scenes=[
   dict(at=(58.1, 60.3), head='Drawn live from speech. It started like this.'),
   dict(at=(28.15, 33.6), head='Talk, and it draws.', wide=(640, 130, 1345, 820), tall=(640, 130, 1345, 830)),
   dict(at=(35.22, 39.4), head='Talk, and it draws.', wide=(640, 130, 1345, 820), tall=(640, 130, 1345, 830)),
   dict(at=(39.7, 45.1), head='One sentence at a time.', wide=(640, 130, 1345, 820), tall=(640, 130, 1345, 830)),
   dict(at=(45.43, 51.8), head='It closes the loop.')]),
 'point': dict(run='point-1216-044612', notes=True, credit='Film: Big Buck Bunny, (c) 2008 Blender Foundation, www.bigbuckbunny.org, CC BY 3.0', foot='Claude chose the boxes; on Linux they are added to the video afterwards. Film: Big Buck Bunny, CC BY 3.0.', scenes=[
   dict(at=(46.85, 48.6), head='Claude shows you around a new program.', tall=(0, 0, 1000, 900)),
   dict(at=(40.7, 48.3), head='It starts with a question.', tall=(0, 0, 1000, 900), hold=9),
   dict(at=(48.3, 50.3), head='It starts with a question.', tall=(600, 0, 1600, 900)),
   dict(at=(50.4, 58.8), head='Then it shows you where to click.', wide=(0, 570, 800, 900), tall=(0, 560, 420, 900), notes_from=53, hold=8)]),
 'editor': dict(run='editor-1216-045450', wide=(0, 85, 1290, 815), tall=(130, 480, 830, 900), credit='Film: Big Buck Bunny, (c) 2008 Blender Foundation, www.bigbuckbunny.org, CC BY 3.0', foot='Shotcut editor. Film: Big Buck Bunny, Blender Foundation, CC BY 3.0.', scenes=[
   dict(at=(49.7, 51.3), head='Edited by voice. It started like this.', stack=[(602, 90, 1284, 475), (0, 85, 592, 400)]),
   dict(at=(15.12, 23.9), head='Cut at ten seconds.', hold=4, stack=[(602, 90, 1284, 475), (130, 640, 640, 900)]),
   dict(at=(26.95, 32.0), head='Delete the first part.', stack=[(602, 90, 1284, 475), (130, 640, 640, 900)]),
   dict(at=(33.72, 40.0), head='Add a filter.', hold=5, stack=[(602, 90, 1284, 475), (0, 85, 592, 400)]),
   dict(at=(49.3, 51.1), head='9 seconds later, it is at 200.', stack=[(602, 90, 1284, 475), (0, 85, 592, 400)]),
   dict(at=(53.35, 58.0), head='Change your mind.', stack=[(602, 90, 1284, 475), (0, 85, 592, 400)])]),
}
