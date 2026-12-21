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
const float TAU = 6.28318530718;
float band(float a, float b, float c, float d, float x) {
    return smoothstep(a,b,x) * (1.0 - smoothstep(c,d,x));
}
vec4 pic(vec2 uv) { return texture(source, clamp(uv,vec2(.001),vec2(.999))); }
// Two staggered samples stream the existing photograph in one direction,
// continuously cross-fading when either sample wraps back to its origin.
vec4 flow(vec2 uv, vec2 travel, float cycles) {
    float a = fract(phase / TAU * cycles);
    float b = fract(a + .5);
    float w = abs(2.0 * a - 1.0);
    return mix(pic(uv - travel * (a - .5)), pic(uv - travel * (b - .5)), w);
}
float noiseHash(vec2 p) {
    return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);
}
float noise2(vec2 p) {
    vec2 f = fract(p), i = floor(p);
    f = f*f*(3.0-2.0*f);
    return mix(mix(noiseHash(i),noiseHash(i+vec2(1,0)),f.x),
               mix(noiseHash(i+vec2(0,1)),noiseHash(i+vec2(1,1)),f.x),f.y);
}
float mistNoise(vec2 p) {
    return .65*noise2(p) + .25*noise2(p*2.13+4.0) + .10*noise2(p*4.31-2.0);
}
// Cross-faded directional mist, rather than stationary brightness oscillation.
float driftingMist(vec2 uv) {
    float a=fract(phase/TAU), b=fract(a+.5), w=abs(2.0*a-1.0);
    vec2 p=uv*vec2(9.0,34.0);
    return mix(mistNoise(p-vec2(a*4.5,a*.55)),
               mistNoise(p-vec2(b*4.5,b*.55)), w);
}
void main() {
    vec2 p = qt_TexCoord0;
    vec2 uv = (p-.5)*crop+.5;
    vec4 original=pic(uv), c=original;
    float water=0.0, cloud=0.0, fog=0.0, falls=0.0, aurora=0.0, rays=0.0;
    vec3 mistTint=vec3(.63,.72,.82);
    vec2 cloudTravel=vec2(.11,.01);
    if (style >= -.5 && style < .5) {
        water=band(.64,.69,.94,1.01,uv.y)*(1.0-smoothstep(.76,.94,uv.x));
        cloud=band(.02,.07,.38,.47,uv.y)*(1.0-smoothstep(.71,.79,uv.x));
        fog=band(.32,.40,.57,.65,uv.y)*band(.24,.43,.82,.97,uv.x);
        mistTint=vec3(.54,.57,.68);
    } else if (style >= .5 && style < 1.5) {
        water=smoothstep(.70,.79,uv.y)*(1.0-smoothstep(.63,.82,uv.x));
        cloud=band(.01,.06,.39,.54,uv.y)*(1.0-smoothstep(.73,.85,uv.x));
        fog=band(.54,.63,.83,.95,uv.y)*band(.52,.67,.82,.94,uv.x);
        mistTint=vec3(.68,.73,.73);
        cloudTravel=vec2(.15,.025);
    } else if (style >= 1.5 && style < 2.5) {
        cloud=band(.00,.06,.37,.48,uv.y)*(1.0-smoothstep(.74,.84,uv.x));
        fog=band(.56,.63,.80,.88,uv.y)*smoothstep(.16,.45,uv.x);
        mistTint=vec3(.86,.41,.25);
        cloudTravel=vec2(.13,.014);
    } else if (style >= 2.5 && style < 3.5) {
        water=smoothstep(.73,.81,uv.y)*smoothstep(.54,.72,uv.x);
        // Prefer the actual bright turquoise waterfall, leaving dark cliff texture intact.
        float cool=smoothstep(.025,.13,original.b-original.r);
        float bright=smoothstep(.22,.60,max(original.g,original.b));
        falls=band(.77,.84,.95,1.01,uv.x)*band(.10,.18,.69,.76,uv.y)*cool*bright;
        fog=band(.44,.55,.74,.84,uv.y)*band(.35,.57,.87,.99,uv.x);
        mistTint=vec3(.47,.75,.80);
    } else if (style >= 3.5 && style < 4.5) {
        water=smoothstep(.77,.82,uv.y);
        float centre=.92-.65*uv.x;
        aurora=smoothstep(.39,.57,uv.x)*band(centre-.18,centre-.095,centre+.075,centre+.15,uv.y);
        // Animated aurora is limited to sky, with emphasis on the colored curtain.
        float hue=max(original.g,original.b)-original.r;
        aurora*=smoothstep(.025,.16,hue);
    } else if (style >= 4.5) {
        water=smoothstep(.60,.70,uv.y)*(1.0-smoothstep(.79,.97,uv.x));
        cloud=band(.01,.045,.37,.48,uv.y)*band(.08,.23,.76,.95,uv.x);
        rays=band(.14,.23,.57,.64,uv.y)*band(.45,.61,.9,.98,uv.x);
        fog=band(.53,.61,.73,.81,uv.y)*band(.49,.63,.92,1.0,uv.x);
        mistTint=vec3(.89,.64,.34);
        cloudTravel=vec2(.09,.008);
    }
    if (cloud>.003) {
        c=mix(c,flow(uv,cloudTravel,1.0),cloud*.82);
    }
    if (water>.003) {
        vec2 waveUV=uv;
        // Perspective-compressed ripples and moving wave crests.
        waveUV.x+=water*(.013*sin(uv.y*83.0-phase*4.0)+.007*sin(uv.y*46.0+uv.x*12.0-phase*3.0));
        waveUV.y+=water*.007*sin(uv.y*72.0+uv.x*14.0-phase*4.0);
        vec2 waterTravel=style>.5 && style<1.5 ? vec2(.07,.06) : vec2(.048,.028);
        if(style>4.5) waterTravel=vec2(.055,.05);
        vec4 moving=flow(waveUV,waterTravel,3.0);
        c=mix(c,moving,water*.88);
        float crest=pow(.5+.5*sin(uv.y*100.0+uv.x*8.0-phase*5.0),4.0);
        c.rgb*=1.0+water*(.14*crest-.045);
    }
    if (falls>.003) {
        vec2 flowing=uv+vec2(.003*sin(uv.y*106.0-phase*3.0),0);
        c=mix(c,flow(flowing,vec2(.0,.19),3.0),falls*.92);
        c.rgb+=falls*vec3(.025,.065,.074)*(.5+.5*sin(uv.y*45.0-phase*5.0));
    }
    if (aurora>.003) {
        vec2 curtain=uv+vec2(.019*sin(uv.y*22.0-phase*2.0),.015*sin(uv.x*23.0-phase));
        vec4 moving=flow(curtain,vec2(.10,-.018),1.0);
        c=mix(c,moving,aurora*.85);
        float shimmer=.5+.5*sin(uv.x*32.0+uv.y*6.0-phase*3.0);
        c.rgb+=aurora*(.10+.16*shimmer)*vec3(.25,.80,.64);
    }
    if (fog>.003) {
        float moving=driftingMist(uv);
        float density=smoothstep(.36,.74,moving)*fog;
        c.rgb=mix(c.rgb, mistTint, density*.25);
    }
    if (rays>.003) {
        float shimmer=.55+.45*sin((uv.x+uv.y*.30)*16.0-phase*2.0);
        float warm=smoothstep(.04,.20,original.r-original.b);
        c.rgb+=rays*warm*shimmer*vec3(.13,.075,.025);
    }
    float alpha=reveal;
    if (reveal>0.0 && reveal<1.0 && effect>.5) {
        float edge=effect<1.5 ? length((p-vec2(.68,.43))*vec2(1.0,.78))/.88 : dot(p,vec2(.73,.27));
        alpha=1.0-smoothstep(reveal-.12,reveal+.12,edge);
    }
    fragColor=vec4(clamp(c.rgb,0.0,1.0), c.a)*(alpha*qt_Opacity);
}
