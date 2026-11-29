GIFT TALLY
Live TikTok gift total and top-gifters board for OBS.

START
  1. Double-click "Start Gift Tally.bat"  (a window stays open - that is the app, leave it running)
  2. Your browser opens the setup page. Enter the TikTok username, click Save, then Test connection.
  3. Copy the overlay link from the setup page into OBS: Sources > + > Browser, paste it,
     width 900, height 620.

TRY IT FIRST
  Start with:  Start Gift Tally.bat --demo
  It sends fake gifts and keeps a separate demo total, so you can set up the look before going live.

CHANGING THE LOOK
  Setup page > Appearance: theme, colors, size, font, texts, and a custom CSS box.
  You can also edit data\custom.css in any text editor - the overlay updates when you save.
  Want to change the HTML itself? Appearance > "Edit the overlay HTML itself".

STARTED LATE / NUMBERS WRONG
  Setup page > Numbers: set the total to a dollar amount, or add/subtract a gifter.

IF IT SAYS "BLOCKED BY TIKTOK"
  It slows its retries on its own - often that is enough. For fewer blocks, open Advanced and add
  a session ID from a spare TikTok account and/or a sign API key.

YOUR DATA
  Everything you set up lives in the "data" folder (settings, running total, custom.css, tally.log).
  To update the app, extract the new version over the old folder. The data folder is never touched.
  If something breaks, send tally.log (it contains no passwords).

PRIVACY
  Runs only on your computer. The only internet connection is to TikTok. No accounts, no analytics.
  The setup page and overlay are reachable only from this computer.
