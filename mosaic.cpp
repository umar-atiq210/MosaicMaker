// MosaicMaker: makes a big photo from thousands of small photos (tiles)
// Run: ./mosaic photo tilesFolder output cellSize tileSize threads maxReuse colorPercent

#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"
#include <omp.h>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <vector>
using namespace std;

// One colour
struct Color {
    float r, g, b;
};

// One photo. The pixels are saved in one long list, row by row.
struct Image {
    int width = 0;
    int height = 0;
    vector<Color> pixels;
};

// One small photo and its average colour
struct Tile {
    Image image;
    Color average;
};

// One tile and how different its colour is from a cell
struct Match {
    float difference;
    int tile;
};

// ---------- Helper functions ----------

// Open a photo from the disk
Image openImage(string path) {
    Image img;
    int channels;
    unsigned char* data = stbi_load(path.c_str(), &img.width, &img.height, &channels, 3);
    if (data == NULL) return Image();      // photo did not open, return an empty image

    int total = img.width * img.height;
    img.pixels.resize(total);
    for (int i = 0; i < total; i++) {
        img.pixels[i].r = data[i * 3];
        img.pixels[i].g = data[i * 3 + 1];
        img.pixels[i].b = data[i * 3 + 2];
    }
    stbi_image_free(data);
    return img;
}

// Average colour of a square part of a photo
Color averageColor(const Image& img, int startX, int startY, int size) {
    Color sum = {0, 0, 0};
    for (int y = startY; y < startY + size; y++) {
        for (int x = startX; x < startX + size; x++) {
            Color p = img.pixels[y * img.width + x];
            sum.r += p.r;
            sum.g += p.g;
            sum.b += p.b;
        }
    }
    int count = size * size;
    Color average = {sum.r / count, sum.g / count, sum.b / count};
    return average;
}

// How different two colours are (small answer = similar colours)
float colorDifference(Color a, Color b) {
    float r = a.r - b.r;
    float g = a.g - b.g;
    float bl = a.b - b.b;
    return r * r + g * g + bl * bl;
}

// Make a photo square and change its size
Image resizeImage(const Image& img, int size) {
    Image small;
    small.width = size;
    small.height = size;
    small.pixels.resize(size * size);
    int side = min(img.width, img.height);
    for (int y = 0; y < size; y++) {
        for (int x = 0; x < size; x++) {
            int oldX = x * side / size;
            int oldY = y * side / size;
            small.pixels[y * size + x] = img.pixels[oldY * img.width + oldX];
        }
    }
    return small;
}

// Used by sort: the smaller difference comes first
bool isBetter(Match a, Match b) {
    if (a.difference == b.difference) return a.tile < b.tile;
    return a.difference < b.difference;
}

// Is this tile already used close to this cell?
bool usedNearby(const vector<int>& choice, int cols, int row, int col, int tile) {
    for (int r = max(0, row - 2); r <= row; r++) {
        for (int c = max(0, col - 2); c <= min(cols - 1, col + 2); c++) {
            if (choice[r * cols + c] == tile) return true;
        }
    }
    return false;
}

// ---------- The 4 main steps ----------

// STEP 1 (parallel): open all tiles and find their average colours
vector<Tile> loadTiles(string folder, int tileSize) {
    vector<string> files;
    for (auto& file : filesystem::directory_iterator(folder)) {
        string type = file.path().extension().string();
        if (type == ".png" || type == ".jpg" || type == ".jpeg") {
            files.push_back(file.path().string());
        }
    }
    sort(files.begin(), files.end());

    int count = files.size();
    vector<Tile> all(count);
    #pragma omp parallel for schedule(dynamic, 16)
    for (int i = 0; i < count; i++) {
        Image img = openImage(files[i]);
        if (img.width > 0) {
            all[i].image = resizeImage(img, tileSize);
            all[i].average = averageColor(all[i].image, 0, 0, tileSize);
        }
    }

    // keep only the photos that opened correctly
    vector<Tile> good;
    for (int i = 0; i < count; i++) {
        if (all[i].image.width > 0) good.push_back(all[i]);
    }
    return good;
}

// STEP 2 (parallel): for every cell, find the 30 tiles with the closest colours
vector<vector<int>> matchTiles(const vector<Color>& cellColors, const vector<Tile>& tiles) {
    int cells = cellColors.size();
    int tileCount = tiles.size();
    int keep = min(30, tileCount);
    vector<vector<int>> best(cells);

    #pragma omp parallel for schedule(static)
    for (int i = 0; i < cells; i++) {
        vector<Match> matches(tileCount);
        for (int t = 0; t < tileCount; t++) {
            matches[t].difference = colorDifference(cellColors[i], tiles[t].average);
            matches[t].tile = t;
        }
        sort(matches.begin(), matches.end(), isBetter);
        for (int k = 0; k < keep; k++) {
            best[i].push_back(matches[k].tile);
        }
    }
    return best;
}

// STEP 3 (not parallel): choose one tile for every cell
vector<int> chooseTiles(const vector<vector<int>>& best, const vector<Color>& cellColors,
                        const vector<Tile>& tiles, int rows, int cols, int maxReuse) {
    int tileCount = tiles.size();
    vector<int> choice(rows * cols, -1);   // -1 means no tile is chosen yet
    vector<int> used(tileCount, 0);        // how many times each tile is used

    for (int row = 0; row < rows; row++) {
        for (int col = 0; col < cols; col++) {
            int cell = row * cols + col;
            int answer = -1;

            // first try the 30 closest tiles
            for (int tile : best[cell]) {
                bool limitReached = (maxReuse > 0 && used[tile] >= maxReuse);
                if (!limitReached && !usedNearby(choice, cols, row, col, tile)) {
                    answer = tile;
                    break;
                }
            }

            // all 30 were refused: check every tile with the same two rules
            if (answer == -1) {
                float smallest = 1000000;
                for (int t = 0; t < tileCount; t++) {
                    float difference = colorDifference(cellColors[cell], tiles[t].average);
                    bool limitReached = (maxReuse > 0 && used[t] >= maxReuse);
                    if (!limitReached && difference < smallest && !usedNearby(choice, cols, row, col, t)) {
                        smallest = difference;
                        answer = t;
                    }
                }
            }

            // every tile reached the limit (too few tiles): use the closest one again
            if (answer == -1) answer = best[cell][0];

            choice[cell] = answer;
            used[answer]++;
        }
    }
    return choice;
}

// Keep a colour value between 0 and 255
unsigned char limitColor(float value) {
    if (value < 0) return 0;
    if (value > 255) return 255;
    return value;
}

// STEP 4 (parallel): put the chosen tiles in the final photo
vector<unsigned char> drawMosaic(const vector<int>& choice, const vector<Tile>& tiles,
                                 const vector<Color>& cellColors, int rows, int cols,
                                 int tileSize, float colorPercent) {
    int width = cols * tileSize;
    int height = rows * tileSize;
    vector<unsigned char> output((size_t)width * height * 3);

    #pragma omp parallel for schedule(static)
    for (int cell = 0; cell < rows * cols; cell++) {
        int row = cell / cols;
        int col = cell % cols;
        const Tile& tile = tiles[choice[cell]];

        // how much colour to add so the tile looks closer to the cell
        float addR = (cellColors[cell].r - tile.average.r) * colorPercent / 100;
        float addG = (cellColors[cell].g - tile.average.g) * colorPercent / 100;
        float addB = (cellColors[cell].b - tile.average.b) * colorPercent / 100;

        for (int y = 0; y < tileSize; y++) {
            for (int x = 0; x < tileSize; x++) {
                Color p = tile.image.pixels[y * tileSize + x];
                int outX = col * tileSize + x;
                int outY = row * tileSize + y;
                size_t place = ((size_t)outY * width + outX) * 3;
                output[place]     = limitColor(p.r + addR);
                output[place + 1] = limitColor(p.g + addG);
                output[place + 2] = limitColor(p.b + addB);
            }
        }
    }
    return output;
}

// ---------- The program starts here ----------

int main(int argc, char** argv) {
    if (argc != 9) {
        printf("Run: ./mosaic photo tilesFolder output cellSize tileSize threads maxReuse colorPercent\n");
        return 1;
    }

    // Read the settings from the command
    string photoPath   = argv[1];
    string tilesFolder = argv[2];
    string outputPath  = argv[3];
    int cellSize       = atoi(argv[4]);
    int tileSize       = atoi(argv[5]);
    int threads        = atoi(argv[6]);
    int maxReuse       = atoi(argv[7]);
    float colorPercent = atof(argv[8]);

    if (cellSize < 1 || tileSize < 1 || threads < 1 || maxReuse < 0 || colorPercent < 0 || colorPercent > 100) {
        printf("Error: wrong settings\n");
        return 1;
    }
    omp_set_num_threads(threads);

    // Open the main photo and divide it into cells
    Image photo = openImage(photoPath);
    if (photo.width == 0) {
        printf("Error: cannot open the photo\n");
        return 1;
    }
    int cols = photo.width / cellSize;
    int rows = photo.height / cellSize;
    int cells = rows * cols;
    if (cells == 0) {
        printf("Error: cell size is bigger than the photo\n");
        return 1;
    }
    if ((double)cells * tileSize * tileSize > 200000000) {
        printf("Error: the mosaic is too big, use a bigger cell size\n");
        return 1;
    }
    if (!filesystem::is_directory(tilesFolder)) {
        printf("Error: tiles folder not found\n");
        return 1;
    }

    // STEP 1
    double time0 = omp_get_wtime();
    vector<Tile> tiles = loadTiles(tilesFolder, tileSize);
    if (tiles.size() == 0) {
        printf("Error: no photos in the tiles folder\n");
        return 1;
    }

    // STEP 2
    double time1 = omp_get_wtime();
    vector<Color> cellColors(cells);
    #pragma omp parallel for schedule(static)
    for (int i = 0; i < cells; i++) {
        int row = i / cols;
        int col = i % cols;
        cellColors[i] = averageColor(photo, col * cellSize, row * cellSize, cellSize);
    }
    vector<vector<int>> best = matchTiles(cellColors, tiles);

    // STEP 3
    double time2 = omp_get_wtime();
    vector<int> choice = chooseTiles(best, cellColors, tiles, rows, cols, maxReuse);

    // STEP 4
    double time3 = omp_get_wtime();
    vector<unsigned char> output = drawMosaic(choice, tiles, cellColors, rows, cols, tileSize, colorPercent);
    double time4 = omp_get_wtime();

    // Save the mosaic
    int width = cols * tileSize;
    int height = rows * tileSize;
    int saved = stbi_write_png(outputPath.c_str(), width, height, 3, output.data(), width * 3);
    if (saved == 0) {
        printf("Error: cannot save the mosaic\n");
        return 1;
    }

    // Count how many times the most used tile was used
    vector<int> used(tiles.size(), 0);
    int mostUsed = 0;
    for (int tile : choice) {
        used[tile]++;
        mostUsed = max(mostUsed, used[tile]);
    }

    // Show the result
    printf("Threads: %d\n", threads);
    printf("Tiles: %d\n", (int)tiles.size());
    printf("Cells: %d (%d x %d)\n", cells, cols, rows);
    printf("Most used tile: %d times\n", mostUsed);
    printf("Step 1 open tiles  : %.3f s\n", time1 - time0);
    printf("Step 2 match tiles : %.3f s\n", time2 - time1);
    printf("Step 3 choose tiles: %.3f s\n", time3 - time2);
    printf("Step 4 draw mosaic : %.3f s\n", time4 - time3);
    printf("Total time         : %.3f s\n", time4 - time0);
    printf("Saved: %s (%d x %d)\n", outputPath.c_str(), width, height);
    return 0;
}
