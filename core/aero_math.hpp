// core/aero_math.hpp
#pragma once

namespace aero {
    // A standard 3D Vector tightly packed for CPU SIMD instructions
    struct Vec3 {
        float x, y, z;
        
        Vec3(float _x = 0.0f, float _y = 0.0f, float _z = 0.0f) 
            : x(_x), y(_y), z(_z) {}

        // Fast inline addition
        inline Vec3 operator+(const Vec3& other) const {
            return Vec3(x + other.x, y + other.y, z + other.z);
        }
    };
    
    // Fixed-Point math mock-up for 10-year-old CPUs without floating point units
    struct FixedPoint {
        int value; // Stored as integer to prevent CPU floating-point stall
    };
}