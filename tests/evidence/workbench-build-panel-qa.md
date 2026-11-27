# Workbench build panel

The reference is the selected Jade and Glacier Workbench design. The comparison used the single-run preview on its second compiler input and the application replay on its second compiler input, both at an 875 px viewport. The preview targets ARM64. The recorded Windows baseline targets x86-64.

The first comparison showed a missing processor in Run history, duplicated phase lettering and a filename inheriting the heading font. The history view now mounts the processor circuit, the matrix has one visible label with an accessible text equivalent, and source filenames use monospace. The second comparison confirmed that the source, executable and processor share a horizontal trace and that the underlight sits beneath the die.

The recorded baseline showed five compilation commands for the declared target, followed by its link command. Replay, pause, resume and return to review worked. The live-status check used a captured runner update from the same journey. It showed the reported phase and identified the planned inputs while the compiler log was pending.

The single-run board fit at widths of 320, 390, 768, 1100 and 1440 px. Both comparison lanes rendered in Jade and Glacier. The reduced-motion check confirmed that the traveling packet animation was disabled. All 44 existing frontend tests passed.

final result: passed
