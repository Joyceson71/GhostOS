#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float phase;
    float style;
    float reveal;
    float effect;
    vec2 crop;
};
layout(binding = 1) uniform sampler2D source;
float band(float a, float b, float c, float d, float x) {
    return smoothstep(a,b,x) * (1.0 - smoothstep(c,d,x));
}
void main() {
    vec2 p = qt_TexCoord0;
    vec2 uv = (p-0.5)*crop+0.5;
    // Localized displacement of the existing image, not floating shapes.
    float water = 0.0, mist = 0.0, fall = 0.0, glow = 0.0;
    if (style > -0.5 && style < 0.5) {
        water = band(.64,.70,.88,.98,uv.y) * (1.0-smoothstep(.76,.94,uv.x));
        mist = band(.16,.23,.42,.49,uv.y) * band(.35,.5,.75,.83,uv.x);
    } else if (style < 1.5 && style > .5) {
        water = smoothstep(.71,.81,uv.y)*(1.0-smoothstep(.62,.8,uv.x));
        mist = band(.03,.09,.3,.4,uv.y)*(1.0-smoothstep(.7,.84,uv.x));
    } else if (style < 2.5 && style > 1.5) {
        mist = band(.60,.65,.77,.85,uv.y)*smoothstep(.23,.55,uv.x);
        glow = .35 * band(.3,.4,.57,.64,uv.y);
    } else if (style < 3.5 && style > 2.5) {
        water = smoothstep(.74,.82,uv.y)*smoothstep(.52,.74,uv.x);
        fall = band(.79,.85,.94,.99,uv.x)*band(.15,.25,.67,.75,uv.y);
        mist = band(.51,.58,.72,.79,uv.y)*band(.51,.61,.78,.87,uv.x);
    } else if (style < 4.5 && style > 3.5) {
        water = smoothstep(.77,.83,uv.y);
        mist = band(.45,.6,.85,.98,uv.x)*band(.32,.42,.60,.68,uv.y);
        glow = mist;
    } else if (style > 4.5) {
        water = smoothstep(.61,.74,uv.y)*(1.0-smoothstep(.75,.93,uv.x));
        mist = band(.15,.25,.40,.51,uv.y)*band(.48,.64,.87,.97,uv.x);
        glow = mist;
    }
    uv.x += water * (.0035*sin(uv.y*104.0-phase*3.0)+.0015*sin(uv.y*57.0+phase*2.0));
    uv.y += water * .0016*sin(uv.x*42.0+uv.y*52.0-phase*2.0);
    uv.x += mist * .006*sin(phase + uv.y*7.0);
    uv.y += mist * .002*sin(phase*2.0+uv.x*5.0);
    uv.y += fall * .008*sin(uv.y*118.0-phase*4.0);
    vec4 c = texture(source, clamp(uv,vec2(.001),vec2(.999)));
    c.rgb *= 1.0 + glow*.055*sin(phase);
    float alpha = reveal;
    if (reveal > 0.0 && reveal < 1.0 && effect > .5) {
        float edge = effect < 1.5 ? length((p-vec2(.68,.43))*vec2(1.0,.78))/.88 : dot(p,vec2(.73,.27));
        alpha = 1.0 - smoothstep(reveal-.12, reveal+.12, edge);
    }
    fragColor = c * (alpha * qt_Opacity);
}
