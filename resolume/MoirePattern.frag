// Magic Moire Studio pattern generator, one layer, for Resolume (FFGL source).
//
// The same 17 patterns as moire_studio.render_pattern(), drawn procedurally so it
// stays sharp at any composition size. The patterns live in MoireField.glsl, which
// CMake puts in front of this file; the FFGL quickstart prepends its header before that:
//   #version 410 core, out vec4 fragColor, uniform vec2 resolution, and one
//   uniform per parameter: Pattern, Spacing, Weight, Count, Spin, Angle,
//   OffsetX, OffsetY, Color (vec3), Background, Zoom, Curl.
// Rotation (radians, Angle + accumulated Spin) and Bend (the spirals' curl, -1..1, eased
// as the app's blend.bend_at does) are set by the plugin each frame.

uniform float Rotation;
uniform float Bend;

void main()
{
    // pixel coordinates: origin at the frame centre, y pointing down
    vec2 p = vec2(gl_FragCoord.x, resolution.y - gl_FragCoord.y) - resolution * 0.5;
    vec2 d = p - vec2(OffsetX, OffsetY) * resolution * 0.5;   // offsets: -1..1 = edge to edge
    float c = cos(Rotation), s = sin(Rotation);
    vec2 q = vec2(c * d.x + s * d.y, -s * d.x + c * d.y);    // undo the clockwise turn
    float ref = max(resolution.x, resolution.y);
    Field f = patternField(int(Pattern + 0.5), q / Zoom, Spacing, floor(Count + 0.5), ref, Bend);
    float a = shade(fieldSD(f, Weight, Spacing * Zoom, 0.0), 0, 0.0);

    int bg = int(Background + 0.5);                          // 0 transparent, 1 black, 2 white
    if (bg == 0) fragColor = vec4(Color, a);
    else fragColor = vec4(mix(bg == 1 ? vec3(0.0) : vec3(1.0), Color, a), 1.0);
}
