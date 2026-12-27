# Setup and product walkthrough

[Watch the guide](https://twiggy-genie-six-mu.vercel.app/walkthrough.html) · [Transcript](media/walkthrough-transcript.txt) · [Chapter timing](media/chapters.json)

The 3:01 guide covers Windows setup, environment configuration, choosing a verified dish, review and confirmation, tracking and cancellation, a separate high-value cart, MCP access and phone navigation. The README includes the complete copyable commands for Windows and macOS/Linux.

Application panels are actual desktop and phone captures. Setup commands are instructional reference panels. The ordinary order was placed and cancelled in an isolated test account; the separate ₹2,401 cart was declined and removed. All orders are simulated. No real keys or private account details appear.

The video uses local synthetic English narration, selectable captions and no music. The native player has chapter controls and a transcript link. On phones, use fullscreen for detailed application text.

The exported MP4 is H.264, 1920×1080, 30 fps with AAC stereo audio at 48 kHz. It lasts 181 seconds and occupies 13,073,546 bytes. Audio measurement found -17.4 LUFS integrated loudness, -1.1 dB true peak and zero clipping events. All chapter frames and cut samples were visually reviewed; the composition checker reported no layout, contrast, runtime or audio findings. The recorded voice was not subjectively auditioned in this environment.

The build publishes the player and media as static Vercel files. Local FastAPI exposes equivalent routes. The integration suite verifies a real MP4 range request returns HTTP 206 so seeking does not require downloading the whole video. Updating the media requires replacing the MP4, poster, captions and chapter metadata together, rebuilding and checking playback.

The final live review verified playback, seeking, the caption option and chapter links. The MP4, poster, transcript and captions returned successful responses; a partial MP4 request returned 206. Setup, high-value and phone frames were also inspected directly from the exported video.

This guide demonstrates behavior; measured model results and remaining reliability observations are documented separately in [evaluation](EVALUATION.md).
