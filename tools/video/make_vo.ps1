# Generate the voiceover WAVs with the built-in Windows voice.
$ErrorActionPreference = "Stop"
$dir = "C:\Users\Suleiman Abdulkadir\IdeaProjects\QNX\deadline-doctor\docs\video\vo"
New-Item -ItemType Directory -Force $dir | Out-Null

Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.SelectVoice("Microsoft Zira Desktop")
$synth.Rate = -2

$texts = [ordered]@{
  "01_title"        = "Deadline Doctor. Find the deadline miss, name the culprit, and prove the fix. A real-time analysis tool for QNX 8.0."
  "02_problem"      = "Here's the classic bug. The high-priority thread H needs a lock held by the low-priority thread L. A medium thread M preempts L, so L can't release the lock, and H misses its deadline even though it outranks everyone. This is priority inversion."
  "03_architecture" = "QNX records every scheduling decision in a kernel trace. Deadline Doctor parses that trace, rebuilds each thread's state, and checks every job against its deadline."
  "04_capture"      = "We run a small workload on QNX 8.0 in QEMU: three threads on one CPU, with a three millisecond deadline. Using a semaphore, the program itself counted forty-four missed jobs, with a worst response of eleven point seven milliseconds."
  "05_compare"      = "From the trace alone, the tool finds the same forty-four misses, and three hundred sixty-seven milliseconds of inversion. Switching to a priority-inheritance mutex changes one line: misses drop to two, worst response to six point eight milliseconds, and inversion to zero."
  "06_pi"           = "This is the priority-inheritance run. Two misses, six point eight milliseconds worst response. The remaining misses are honest: inheritance bounds the wait by the critical section. It doesn't make it zero."
  "07_breadth"      = "The same analysis covers CPU hogs capped by the sporadic scheduler, and server chains across processes. And a codelab walks through all of it."
  "08_end"          = "Deadline Doctor. Built on QNX 8.0."
}

foreach ($name in $texts.Keys) {
    $path = Join-Path $dir "$name.wav"
    $synth.SetOutputToWaveFile($path)
    $synth.Speak($texts[$name])
    $synth.SetOutputToNull()
    Write-Host "wrote $name.wav"
}
