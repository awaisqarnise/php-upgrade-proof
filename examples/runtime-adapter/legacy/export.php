<?php
/* This workflow uses PHP 5.2-era syntax and reads synthetic input from stdin. */
while (($line = fgets(STDIN)) !== false) {
    echo $line;
}
