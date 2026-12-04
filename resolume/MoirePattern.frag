// Magic Moire Studio pattern generator, one layer, for Resolume (FFGL source).
//
// The same 17 patterns as moire_studio.render_pattern(), drawn procedurally so it
// stays sharp at any composition size. The FFGL quickstart prepends the header:
//   #version 410 core, out vec4 fragColor, uniform vec2 resolution, and one
//   uniform per parameter: Pattern, Spacing, Weight, Count, Spin, Angle,
//   OffsetX, OffsetY, Color (vec3), Background.
// Rotation (radians, Angle + accumulated Spin) is set by the plugin each frame.
//
// Geometry contract (as in the app): +x right, +y down, + angle turns clockwise,
// pattern centred on the frame centre plus the offset, spacing in output pixels.

uniform float Rotation;

const float TAU = 6.28318530718;

// Anti-aliased coverage of bands where fract(ph) is within duty of 0 (app: stripes()).
float stripes(float ph, float duty)
{
    vec2 g = vec2(dFdx(ph), dFdy(ph));
    g -= floor(g + 0.5);                              // phase wraps (e.g. atan seam) aren't edges
    float w = clamp(length(g), 1e-6, 0.5);
    float dist = abs(fract(ph + 0.5) - 0.5);
    return clamp((duty * 0.5 - dist) / w + 0.5, 0.0, 1.0);
}

float over(float a, float b) { return a + b - a * b; }

float rotx(vec2 q, float deg)
{
    float a = radians(deg);
    return q.x * cos(a) + q.y * sin(a);
}

float pattern(int kind, vec2 q, float P, float duty, float n, float ref)
{
    float x = q.x, y = q.y;
    float r = length(q);
    float th = atan(y, x);
    if (kind == 0) return stripes(x / P, duty);                                         // lines
    if (kind == 1) return stripes((y + P * 1.5 * sin(x / (P * 4.0))) / P, duty);        // wavy lines
    if (kind == 2) return stripes(r / P, duty);                                         // circles
    if (kind == 3) return stripes(r * r / (P * ref), duty);                             // zone plate
    if (kind == 4) return stripes(th / TAU * n, duty);                                  // radial
    if (kind == 5) return stripes(r / P - n * th / TAU, duty);                          // spiral
    if (kind == 6) return stripes(log(r + 1.0) * (ref / (8.0 * P)) - n * th / TAU, duty);  // log spiral
    if (kind == 7) return over(stripes(r / P, duty * 0.5), stripes(th / TAU * n, duty * 0.5));  // polar grid
    if (kind == 8) return over(stripes(x / P, duty * 0.5), stripes(y / P, duty * 0.5));        // square grid
    if (kind == 9) {                                                                    // triangle grid
        float a = stripes(rotx(q, 0.0) / P, duty * 0.4);
        a = over(a, stripes(rotx(q, 60.0) / P, duty * 0.4));
        return over(a, stripes(rotx(q, 120.0) / P, duty * 0.4));
    }
    if (kind == 10) {                                                                   // checkerboard
        float a = stripes(x / P, 0.5), b = stripes(y / P, 0.5);
        return a + b - 2.0 * a * b;
    }
    if (kind == 11) {                                                                   // dot grid (square)
        vec2 f = (fract(q / P + 0.5) - 0.5) * P;
        return clamp(duty * 0.5 * P - length(f) + 0.5, 0.0, 1.0);
    }
    if (kind == 12) {                                                                   // dot grid (hex)
        float h = P * sqrt(3.0);
        float d1 = length(vec2((fract(x / P + 0.5) - 0.5) * P, (fract(y / h + 0.5) - 0.5) * h));
        float d2 = length(vec2((fract(x / P) - 0.5) * P, (fract(y / h) - 0.5) * h));
        return clamp(duty * 0.5 * P - min(d1, d2) + 0.5, 0.0, 1.0);
    }
    if (kind == 13) return stripes(max(abs(x), abs(y)) / P, duty);                      // concentric squares
    if (kind == 14) return stripes((abs(x) + abs(y)) / P, duty);                        // concentric diamonds
    if (kind == 15) {                                                                   // concentric hexagons
        float m = max(max(abs(rotx(q, 0.0)), abs(rotx(q, 60.0))), abs(rotx(q, 120.0)));
        return stripes(m / P, duty);
    }
    return stripes(x * y / (P * ref / 8.0), duty);                                      // hyperbolic
}

void main()
{
    // pixel coordinates: origin at the frame centre, y pointing down
    vec2 p = vec2(gl_FragCoord.x, resolution.y - gl_FragCoord.y) - resolution * 0.5;
    vec2 d = p - vec2(OffsetX, OffsetY) * resolution * 0.5;   // offsets: -1..1 = edge to edge
    float c = cos(Rotation), s = sin(Rotation);
    vec2 q = vec2(c * d.x + s * d.y, -s * d.x + c * d.y);    // undo the clockwise turn
    float ref = max(resolution.x, resolution.y);
    float a = pattern(int(Pattern + 0.5), q, Spacing, Weight, floor(Count + 0.5), ref);

    int bg = int(Background + 0.5);                          // 0 transparent, 1 black, 2 white
    if (bg == 0) fragColor = vec4(Color, a);
    else fragColor = vec4(mix(bg == 1 ? vec3(0.0) : vec3(1.0), Color, a), 1.0);
}
