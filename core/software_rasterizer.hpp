// core/software_rasterizer.hpp
#pragma once
#include <vector>
#include <iostream>

namespace aero {
    class CPU_Rasterizer {
    private:
        int width, height;
        std::vector<char> frame_buffer; // Raw RAM used as a screen

    public:
        CPU_Rasterizer(int w, int h) : width(w), height(h) {
            // Pre-allocate screen memory to avoid runtime stutter
            frame_buffer.resize(width * height, ' '); 
        }

        void clear() {
            std::fill(frame_buffer.begin(), frame_buffer.end(), ' ');
        }

        // The absolute fastest way to plot a pixel on a CPU
        inline void draw_pixel(int x, int y, char color) {
            if (x >= 0 && x < width && y >= 0 && y < height) {
                frame_buffer[y * width + x] = color;
            }
        }

        // Mock function: Project a 3D coordinate to a 2D screen
        void draw_3d_point(float x, float y, float z) {
            // Basic perspective divide (Orthographic mockup)
            int screen_x = static_cast<int>(x + (width / 2));
            int screen_y = static_cast<int>(y + (height / 2));
            
            draw_pixel(screen_x, screen_y, '#');
        }

        void render_frame() {
            std::cout << "\n--- CPU FRAME RENDERED ---\n";
            // In reality, this pushes the frame_buffer array to the OS window
        }
    };
}