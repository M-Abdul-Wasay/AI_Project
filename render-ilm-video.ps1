$ErrorActionPreference = "Stop"

$root = "C:\Users\wasay\persona-llm"
$outDir = Join-Path $root "ilm-presentation"
$scenesDir = Join-Path $outDir "scenes"
New-Item -ItemType Directory -Force -Path $scenesDir | Out-Null

$logo = Join-Path $root "desktop\public\ilm-mark.png"
$font = "C\:/Windows/Fonts/arial.ttf"
$fontBold = "C\:/Windows/Fonts/arialbd.ttf"
$scenes = @(
  @{ n="01"; kicker="MEET ILM"; title="Your course material."; body="Understood."; accent="4667D9"; question="What is ilm?"; answer="A private study assistant"; tag="STUDY, WITHOUT THE FRICTION" },
  @{ n="02"; kicker="THE STUDY CHALLENGE"; title="Too many slides."; body="Not enough time to make sense of them."; accent="318C86"; question="Where do I start?"; answer="Start with the key ideas"; tag="LESS SEARCHING. MORE LEARNING." },
  @{ n="03"; kicker="BRING YOUR MATERIAL"; title="Your files. One place."; body="PPTX, PDF and DOCX course files."; accent="4667D9"; question="Can I use my lecture PDF?"; answer="Yes. Add it to your study folder."; tag="MADE FOR YOUR COURSE FILES" },
  @{ n="04"; kicker="LOCAL INDEXING"; title="Ilm finds the signal."; body="Lecture content, organized for questions."; accent="318C86"; question="What is this lecture about?"; answer="Three ideas stand out in these slides."; tag="YOUR MATERIAL, READY TO EXPLORE" },
  @{ n="05"; kicker="ASK IN PLAIN LANGUAGE"; title="Ask like a person."; body="No special commands. Just your question."; accent="E8AE52"; question="Explain slide 7 simply"; answer="Think of it as two events happening together."; tag="NATURAL QUESTIONS. CLEAR ANSWERS." },
  @{ n="06"; kicker="GROUNDED IN YOUR SLIDES"; title="Know where it came from."; body="Answers link back to the source slides."; accent="4667D9"; question="Where does that appear?"; answer="Lecture 04  /  Slide 7"; tag="ANSWERS WITH CONTEXT" },
  @{ n="07"; kicker="STEP-BY-STEP HELP"; title="Make hard topics click."; body="Work through practice questions with clarity."; accent="318C86"; question="Help me solve this"; answer="First, identify the known values..."; tag="UNDERSTAND THE HOW, NOT JUST THE WHAT" },
  @{ n="08"; kicker="REVISION, REIMAGINED"; title="Turn slides into notes."; body="Summaries that make review feel manageable."; accent="E8AE52"; question="Make revision notes"; answer="Your lecture notes are ready to review."; tag="FROM LECTURE TO LEARNING" },
  @{ n="09"; kicker="PRIVATE BY DESIGN"; title="Your study stays yours."; body="Runs locally. Works offline."; accent="4667D9"; question="Where are my files processed?"; answer="On your device. Your material stays local."; tag="LOCAL BY DESIGN" },
  @{ n="10"; kicker="ILM  /  STUDY WITH CLARITY"; title="Learn with clarity."; body="Understand the material you already have."; accent="318C86"; question="Ready for your next lecture?"; answer="Ask ilm. Find your way through."; tag="YOUR COURSE MATERIAL, UNDERSTOOD" }
)

foreach ($scene in $scenes) {
  $number = $scene.n
  $kicker = $scene.kicker.ToUpperInvariant()
  $title = $scene.title
  $body = $scene.body
  $accent = $scene.accent
  $question = $scene.question
  $answer = $scene.answer
  $tag = $scene.tag
  $output = Join-Path $scenesDir ("scene-" + $number + ".mp4")

  $filter = "[0:v]" +
    "drawbox=x='-300+50*sin(t*0.48)':y=-260:w=820:h=820:c=0x${accent}@0.12:t=fill," +
    "drawbox=x='1570+45*cos(t*0.37)':y=650:w=630:h=630:c=0x318C86@0.10:t=fill," +
    "drawbox=x='600+60*sin(t*0.7)':y=100:w=2:h=880:c=0x4667D9@0.08:t=fill," +
    "drawbox=x=136:y=130:w=1648:h=2:c=0x182536@0.08:t=fill," +
    "drawbox=x=136:y=950:w=1648:h=2:c=0x182536@0.08:t=fill," +
    "drawbox=x=1010:y=207:w=770:h=690:c=0x182536@0.08:t=fill," +
    "drawbox=x=1000:y=195:w=770:h=690:c=0xFFFFFF:t=fill," +
    "drawbox=x=1000:y=195:w=770:h=690:c=0xDCE4ED@1:t=3," +
    "drawbox=x=1000:y=195:w=770:h=68:c=0xF5F7FB:t=fill," +
    "drawbox=x=1032:y=220:w=16:h=16:c=0x${accent}:t=fill," +
    "drawbox=x=1060:y=220:w=16:h=16:c=0xE8AE52:t=fill," +
    "drawbox=x=1088:y=220:w=16:h=16:c=0x318C86:t=fill," +
    "drawbox=x=1030:y=286:w=320:h=560:c=0xF7F9FC:t=fill," +
    "drawbox=x=1030:y=286:w=320:h=560:c=0xE3E9F0:t=2," +
    "drawbox=x=1372:y=286:w=365:h=560:c=0xFFFFFF:t=fill," +
    "drawbox=x=1372:y=286:w=365:h=560:c=0xE3E9F0:t=2," +
    "drawbox=x=1058:y=344:w=244:h=132:c=0xFFFFFF:t=fill," +
    "drawbox=x=1078:y=364:w=205:h=8:c=0x182536@0.8:t=fill," +
    "drawbox=x=1078:y=392:w=190:h=6:c=0x53637A@0.28:t=fill," +
    "drawbox=x=1078:y=416:w=206:h=6:c=0x53637A@0.22:t=fill," +
    "drawbox=x=1078:y=440:w=157:h=6:c=0x53637A@0.22:t=fill," +
    "drawbox=x=1058:y=494:w=244:h=130:c=0xFFFFFF:t=fill," +
    "drawbox=x=1078:y=520:w=190:h=7:c=0x182536@0.55:t=fill," +
    "drawbox=x='1078+50*sin(t*1.6)':y=551:w=185:h=10:c=0x${accent}@0.65:t=fill," +
    "drawbox=x=1078:y=587:w=153:h=6:c=0x53637A@0.22:t=fill," +
    "drawbox=x=1058:y=642:w=244:h=142:c=0xFFFFFF:t=fill," +
    "drawbox=x=1078:y=674:w=8:h=76:c=0x${accent}:t=fill," +
    "drawbox=x=1100:y=674:w=166:h=6:c=0x53637A@0.24:t=fill," +
    "drawbox=x=1100:y=698:w=145:h=6:c=0x53637A@0.24:t=fill," +
    "drawbox=x=1100:y=722:w=174:h=6:c=0x53637A@0.24:t=fill," +
    "drawbox=x='1410+12*sin(t*0.8)':y=326:w=245:h=76:c=0xEDF1FF:t=fill," +
    "drawbox=x='1410+12*sin(t*0.8)':y=326:w=4:h=76:c=0x4667D9:t=fill," +
    "drawbox=x=1406:y=438:w=292:h=150:c=0xF3F7F7:t=fill," +
    "drawbox=x=1406:y=438:w=5:h=150:c=0x318C86:t=fill," +
    "drawbox=x=1406:y=616:w=255:h=5:c=0x53637A@0.18:t=fill," +
    "drawbox=x=1406:y=638:w=274:h=5:c=0x53637A@0.18:t=fill," +
    "drawbox=x=1406:y=660:w=206:h=5:c=0x53637A@0.18:t=fill," +
    "drawbox=x=1400:y=741:w=320:h=56:c=0xF7F9FC:t=fill," +
    "drawbox=x=1400:y=741:w=320:h=56:c=0xE3E9F0:t=2," +
    "drawbox=x='1408+min(295,t*24)':y=748:w=4:h=42:c=0x${accent}:t=fill," +
    "drawtext=fontfile='$fontBold':text='ILM':fontcolor=0x182536:fontsize=32:x=188:y=77," +
    "drawtext=fontfile='$font':text='OFFLINE STUDY ASSISTANT':fontcolor=0x53637A:fontsize=20:x=270:y=85," +
    "drawtext=fontfile='$fontBold':text='$kicker':fontcolor=0x${accent}:fontsize=21:x=150:y=286," +
    "drawbox=x=150:y=326:w=68:h=5:c=0x${accent}:t=fill," +
    "drawtext=fontfile='$fontBold':text='$title':fontcolor=0x182536:fontsize=63:x=150:y='405+8*sin(t*0.65)':shadowcolor=0xFFFFFF@0.55:shadowx=0:shadowy=2," +
    "drawtext=fontfile='$font':text='$body':fontcolor=0x53637A:fontsize=30:x=150:y=500," +
    "drawbox=x=150:y=586:w=550:h=1:c=0x182536@0.10:t=fill," +
    "drawtext=fontfile='$fontBold':text='$tag':fontcolor=0x53637A:fontsize=16:x=150:y=610," +
    "drawtext=fontfile='$fontBold':text='YOUR COURSE FILES':fontcolor=0x53637A:fontsize=14:x=1058:y=304," +
    "drawtext=fontfile='$fontBold':text='LECTURE 04  /  JOINT DISTRIBUTIONS':fontcolor=0x182536:fontsize=15:x=1078:y=365," +
    "drawtext=fontfile='$font':text='Key concepts from your slides':fontcolor=0x53637A:fontsize=15:x=1078:y=391," +
    "drawtext=fontfile='$fontBold':text='ASK ILM':fontcolor=0x53637A:fontsize=14:x=1400:y=304," +
    "drawtext=fontfile='$font':text='$question':fontcolor=0x182536:fontsize=18:x=1428:y=356," +
    "drawtext=fontfile='$fontBold':text='$answer':fontcolor=0x182536:fontsize=17:x=1428:y=475," +
    "drawtext=fontfile='$fontBold':text='SOURCE  /  SLIDE 07':fontcolor=0x318C86:fontsize=14:x=1428:y=548," +
    "drawtext=fontfile='$font':text='Ask anything about this lecture...':fontcolor=0x7B8797:fontsize=15:x=1424:y=761," +
    "drawtext=fontfile='$font':text='ILM  /  STUDY WITH CLARITY':fontcolor=0x53637A:fontsize=16:x=150:y=986," +
    "drawtext=fontfile='$fontBold':text='$number  /  10':fontcolor=0x${accent}:fontsize=19:x=1650:y=982," +
    "fade=t=in:st=0:d=0.65,fade=t=out:st=11.35:d=0.65[out]"

  $args = @(
    "-hide_banner", "-loglevel", "error", "-y",
    "-f", "lavfi", "-i", "color=c=0xF5F7FB:s=1920x1080:r=30:d=12",
    "-filter_complex", $filter,
    "-map", "[out]", "-an",
    "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
    "-movflags", "+faststart", $output
  )

  & ffmpeg @args
  if ($LASTEXITCODE -ne 0) { throw "FFmpeg failed while rendering scene $number" }
  Write-Host "Rendered landscape scene $number"
}
