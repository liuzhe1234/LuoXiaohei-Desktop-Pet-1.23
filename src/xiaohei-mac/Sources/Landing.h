#pragma once
#include <math.h>

// Pet-space origin is x=110. Low-drop ink spans x=8...237 and the planted
// pads span x=16...191. Keep the tail on screen and use both pads when the
// visible sill allows it. On a narrow strip, retain the existing support.
static inline double xhMatLandingX(double x, double scale,
                                   double screenLeft, double screenRight,
                                   double ledgeLeft, double ledgeRight) {
    double lo=screenLeft+103*scale, hi=screenRight-129*scale;
    double padLo=fmax(lo,ledgeLeft+95*scale), padHi=fmin(hi,ledgeRight-82*scale);
    if (padLo<=padHi) return fmin(padHi,fmax(padLo,x));
    lo=fmax(lo,ledgeLeft+14);
    hi=fmin(hi,ledgeRight-14);
    return lo<=hi ? fmin(hi,fmax(lo,x)) : x;
}
