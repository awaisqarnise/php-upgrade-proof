<?php
/* An intentionally bad change for the demo: destroys significant leading zeros. */
while (($line = fgets(STDIN)) !== false) {
    echo preg_replace('/^0+(?=[0-9])/', '', $line);
}
