# Generate the voiceover WAVs: slow, warm delivery with deliberate pauses.
$ErrorActionPreference = "Stop"
$dir = "C:\Users\Suleiman Abdulkadir\IdeaProjects\QNX\deadline-doctor\docs\video\vo"
New-Item -ItemType Directory -Force $dir | Out-Null

Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.SelectVoice("Microsoft Zira Desktop")
$synth.Rate = -3   # deliberately slow

$texts = [ordered]@{
  "01_title"        = 'Deadline Doctor. <break time="400ms"/> Find the deadline miss. <break time="250ms"/> Name the culprit. <break time="250ms"/> Prove the fix. <break time="400ms"/> Real-time analysis, for QNX 8.0.'
  "02_problem"      = 'Here''s the classic bug. <break time="350ms"/> H needs a lock, held by L. <break time="300ms"/> M wakes up, outranks L, and preempts it. <break time="350ms"/> So L can''t release the lock. <break time="250ms"/> And H waits. <break time="450ms"/> That''s priority inversion.'
  "03_events"       = 'QNX records all of this. <break time="300ms"/> Every scheduling decision becomes a kernel event: ready, running, blocked. <break time="350ms"/> A trace is that story, with timestamps.'
  "04_architecture" = 'Deadline Doctor reads the trace, rebuilds each thread''s timeline, groups events into jobs, and checks every job against its deadline.'
  "05_capture"      = 'We run a small workload on QNX 8.0, in QEMU. <break time="300ms"/> Three threads, one CPU, a three-millisecond deadline. <break time="350ms"/> With a semaphore, the program counted forty-four missed jobs. <break time="250ms"/> Worst response: eleven point seven milliseconds.'
  "06_compare"      = 'From the trace alone, the tool finds the same forty-four misses, <break time="250ms"/> and three hundred sixty-seven milliseconds of inversion. <break time="400ms"/> One line switches to priority inheritance. <break time="300ms"/> Two misses. <break time="250ms"/> Six point eight milliseconds. <break time="400ms"/> Inversion: zero.'
  "07_pi"           = 'That''s the honest result. <break time="350ms"/> Inheritance bounds the wait by the critical section. <break time="250ms"/> It doesn''t make it zero.'
  "08_chain"        = 'The report tells you why. <break time="300ms"/> H waited. L held. M interfered. <break time="350ms"/> With a projected response time, for each fix.'
  "09_breadth"      = 'It also covers sporadic-capped CPU hogs, <break time="250ms"/> server chains, <break time="250ms"/> and a codelab through all of it.'
  "10_end"          = 'Deadline Doctor. <break time="500ms"/> Built on QNX 8.0.'
}

$ns = "http://www.w3.org/2001/10/synthesis"
foreach ($name in $texts.Keys) {
    $ssml = "<speak version='1.0' xmlns='$ns' xml:lang='en-US'>" + $texts[$name] + "</speak>"
    $synth.SetOutputToWaveFile((Join-Path $dir "$name.wav"))
    $synth.SpeakSsml($ssml)
    $synth.SetOutputToNull()
    Write-Host "wrote $name.wav"
}
