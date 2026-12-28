<?php
date_default_timezone_set('UTC');
$base = gmmktime(12, 0, 0, 6, 23, 2010);
$records = array('2010-06-14' => 'R-14', '2010-06-15' => 'R-15', '2010-06-16' => 'R-16');
foreach (array('last week', '-1 week') as $phrase) {
    $start = strtotime($phrase, $base);
    if ($start === false) { fwrite(STDERR, "Could not parse cutoff\n"); exit(1); }
    $day = gmdate('Y-m-d', $start);
    $included = array();
    foreach ($records as $date => $id) {
        if ($date >= $day && $date < '2010-06-23') { $included[] = $id; }
    }
    echo $phrase . ': ' . $day . ' | ' . implode(',', $included) . "\n";
}
