#!/bin/bash
# Tests for MosaicMaker. Run in MSYS2: bash tests.sh
pass=0
fail=0

check() {    # check "name" result   (0 = correct)
    if [ "$2" -eq 0 ]; then echo "PASS  $1"; pass=$((pass + 1))
    else echo "FAIL  $1"; fail=$((fail + 1)); fi
}

must_fail() {    # must_fail "name" "expected message" settings...
    name="$1"; message="$2"; shift 2
    ./mosaic "$@" | grep -q "$message"
    check "$name" $?
}

# Parallel result must be the same as the serial result
./mosaic me.jpg tiles test_1.png 5 32 1 10 30 > /dev/null
serial=$(sha256sum < test_1.png)      # changes if even one byte is different
for t in 2 4 8; do
    ./mosaic me.jpg tiles test_$t.png 5 32 $t 10 30 > /dev/null
    now=$(sha256sum < test_$t.png)
    [ "$serial" = "$now" ]
    check "$t threads give the same mosaic as 1 thread" $?
done

# One tile must not be used more than the limit
used=$(./mosaic me.jpg tiles test_r.png 5 32 4 10 30 | awk '/Most used/{print $4}')
[ "$used" -le 10 ]; check "No tile is used more than 10 times (most used: $used)" $?

# Wrong inputs must give a clear message
must_fail "Missing settings"            "Run:"                  me.jpg tiles
must_fail "Photo does not exist"        "cannot open the photo" no.jpg tiles x.png 5 32 4 10 30
must_fail "Tiles folder does not exist" "folder not found"      me.jpg nofolder x.png 5 32 4 10 30
mkdir -p test_empty
must_fail "Tiles folder is empty"       "no photos"             me.jpg test_empty x.png 5 32 4 10 30
must_fail "Threads = 0"                 "wrong settings"        me.jpg tiles x.png 5 32 0 10 30
must_fail "Colour adjustment = 200"     "wrong settings"        me.jpg tiles x.png 5 32 4 10 200
must_fail "Cell bigger than the photo"  "cell size is bigger"   me.jpg tiles x.png 9000 32 4 10 30
must_fail "Mosaic too big"              "too big"               me.jpg tiles x.png 1 64 4 10 30

rm -f test_*.png
rmdir test_empty
echo "Passed: $pass, Failed: $fail"
