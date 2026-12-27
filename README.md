# MosaicMaker

MosaicMaker makes a big photo from thousands of small photos (a photo mosaic).
The heavy work is done in parallel with C++ and OpenMP. The window is made with Python and Tkinter.

Semester project for Parallel and Distributed Computing, BSCS 7th semester, NUML Islamabad.

## Group members

- Umar Atiq
- Muhammad Junaid Aslam
- Umer Rasheed

## Files

| File | Purpose |
|---|---|
| mosaic.cpp | Parallel engine (C++ and OpenMP) |
| app.py | Application window |
| get_tiles.py | Downloads 6000 small photos (CIFAR-10) |
| tests.sh | 12 tests |
| stb_image.h, stb_image_write.h | Free libraries to read and save images |

## How to run

1. Install Python 3 and MSYS2 UCRT64 with g++.
2. Install Pillow: `python -m pip install pillow`
3. Download the tiles once (about 160 MB): `python get_tiles.py`
4. Compile in MSYS2: `g++ -O2 -fopenmp -static mosaic.cpp -o mosaic`
5. Start the window: `python app.py`

To run the engine without the window:

```
./mosaic photo.jpg tiles out.png 5 32 4 10 30
```

The settings are: photo, tiles folder, output, cell size, tile size, threads, tile reuse limit and colour adjustment (%).

## Tests

Put any photo in the folder with the name `me.jpg` and run `bash tests.sh`.

## Results

Average of 3 runs on a laptop with 4 logical processors, 8692 cells and 6000 tiles:

| Threads | Time (s) | Speedup |
|---|---|---|
| 1 | 10.434 | 1.00 |
| 2 | 5.087 | 2.05 |
| 4 | 2.845 | 3.67 |
| 8 | 2.817 | 3.70 |
