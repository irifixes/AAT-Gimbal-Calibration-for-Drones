# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Text of the Quick Guide tab."""

GUIDE_HTML = """
<h3>Before you start</h3>
<ul>
<li>Take off the propellers and the gimbal cover.</li>
<li>Put the drone on a level, stable surface with room for the gimbal to turn.</li>
<li>Charge the battery to at least half.</li>
<li>Use a data-capable USB cable, straight into the computer. Charge-only cables show no port.</li>
<li>Quit DJI Assistant 2 completely. It locks the serial port.</li>
<li>On Windows, install DJI Assistant 2 once for its USB drivers. Run this app as administrator
only if access is denied.</li>
</ul>

<h3>Calibrate</h3>
<ol>
<li>Leave the app in <b>Live</b> mode. Connect the drone by USB and power it on.</li>
<li>A window pops up: <b>DJI drone connected</b>. Check the model. If the drone does not report it,
choose it yourself. Mini 2 and Mini SE are listed with Mavic Mini (WM160).</li>
<li>Press <b>Start Step 1</b> and keep your hands off the gimbal and the cable.</li>
<li>When it is done, press <b>Start Step 2</b>.</li>
<li>Disconnect USB, open DJI Fly or DJI GO 4, and run <b>Auto Calibration</b> for the gimbal.</li>
</ol>

<h3>What each step does</h3>
<p><b>Step 1, Joint Coarse.</b> The gimbal swings to the ends of its travel, then finds its center. Use
it after fitting or repairing a gimbal, or when the camera sits crooked. About 15 seconds.</p>
<p><b>Step 2, Linear Hall.</b> The gimbal moves slowly through every position so its Hall sensors know
exactly where the camera points. Run it after every Step 1. About 30 seconds, or 55 on Mini 3 and Air 3.</p>

<h3>Live and Demo</h3>
<p><b>Live</b> sends real commands and changes the calibration stored in the drone. <b>Demo</b> uses a
pretend drone for training and never touches USB.</p>

<h3>DJI Mini 3</h3>
<p>The Mini 3 only offers its serial port for about 10 seconds after power-on. Leave
the app open, connect the cable with the drone <b>off</b>, then power it on. If the port is missed, turn on
<b>Auto-Wait for Boot</b>, press <b>Start Step by Step</b> first, and power the drone on after that.</p>

<h3>DJI Air 3</h3>
<p>The Air 3 uses USB bulk, so there is no port to choose. On Windows it needs the USB driver from
DJI Assistant 2. A Mac needs no driver.</p>

<h3>Phantom, Inspire 1 and Matrice 100/600</h3>
<p>These have one automatic calibration (Step 1) and no Hall calibration. They do not report back
to a computer; two beeps from the gimbal mark the end.</p>

<h3>What the result means</h3>
<ul>
<li><b>Success</b>: the gimbal itself reported that calibration finished.</li>
<li><b>Warning</b>: the time ran out without that report. This is common. Judge by whether the
gimbal moved, and finish with Auto Calibration in the DJI app.</li>
<li><b>Error</b>: calibration did not run or was cut off. The Troubleshooting tab lists the fixes.</li>
</ul>

<h3>Drones that are not in the list</h3>
<p>Newer models such as Mini 3 Pro and Mini 4 Pro have no known working calibration command here. Do not
run them under another model.</p>

<h3>Good to know</h3>
<p>This is an unofficial repair tool, not a DJI product. Calibration cannot fix a bent arm, a
damaged cable or a mismatched replacement gimbal.</p>
"""
