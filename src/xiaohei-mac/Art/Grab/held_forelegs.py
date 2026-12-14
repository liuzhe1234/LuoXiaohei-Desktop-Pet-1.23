"""Independent front-paw tracks for a chest-supported Xiaohei.

The film supplies the beat. These two paws are largely hidden in the original
shot, so their strokes are staged for the desktop sprite. Coordinates are in
the unrotated 09 chest space, with the near paw on screen left.
"""
from bisect import bisect_right
import bake as ink


# frame, shoulder x/y, paw centre x/y, elbow offset x/y.
NEAR=(
    (828,89,166, 79,187, -5,3),
    (830,87,166, 69,189, -2,4),
    (832,85,165, 56,197, -3,4),
    (834,86,166, 65,194, -5,3),
    (837,89,166, 78,185, -3,1),
    (840,90,166, 85,185, -3,0),
    (843,89,167, 77,188, -4,4),
    (848,88,166, 72,185, -3,4),
    (852,89,166, 80,185, -3,1),
    (857,89,166, 80,181, -2,1),
    (864,89,166, 80,181, -2,1),
    (867,87,166, 66,180, -3,3),
    (869,85,165, 52,171, -2,3),
    (871,85,166, 60,180, -3,4),
    (874,88,167, 74,191, -5,4),
    (877,89,166, 83,185, -3,1),
    (881,89,166, 81,185, -3,2),
    (885,89,166, 76,191, -3,2),
    (889,89,167, 83,191, -2,1),
)
FAR=(
    # During the deep nod the far wrist folds beneath the chin; its next
    # outward stroke starts as the head lifts on the following exposure.
    (828,131,166, 130,195, 2,1),
    (831,130,166, 123,198, 2,1),
    (834,131,167, 127,198, 2,1),
    (837,133,167, 143,193, 4,5),
    (839,137,166, 167,176, 4,5),
    (841,137,166, 158,186, 4,3),
    (844,133,166, 140,187, 7,5),
    (848,132,166, 130,187, 2,1),
    (853,132,166, 138,182, 3,2),
    (860,132,166, 139,180, 3,2),
    (864,132,166, 139,180, 3,2),
    (868,131,166, 131,184, 2,1),
    # The turned chin projects over this wrist before its outward stroke.
    (870,134,166, 139,184, 2,2),
    (872,137,166, 159,167, 3,4),
    (873,139,165, 169,159, 4,5),
    (875,137,166, 160,167, 4,5),
    (879,134,167, 142,184, 3,3),
    (882,134,167, 145,184, 6,5),
    (886,132,166, 133,185, 5,3),
    (889,132,166, 136,188, 3,2),
)
NEAR_TIMES=tuple(row[0] for row in NEAR)
FAR_TIMES=tuple(row[0] for row in FAR)


def _track(frames,times,frame):
    index=bisect_right(times,frame)
    if index==0:
        return frames[0][1:]
    if index==len(frames):
        return frames[-1][1:]
    start,end=frames[index-1],frames[index]
    u=ink.smooth((frame-start[0])/(end[0]-start[0]))
    return tuple(ink.mix(a,b,u) for a,b in zip(start[1:],end[1:]))


def key(film_frame):
    """Return shoulders, paw centres and elbow offsets in left/right order."""
    near=_track(NEAR,NEAR_TIMES,film_frame)
    far=_track(FAR,FAR_TIMES,film_frame)
    return tuple(near[i:i+2]+far[i:i+2] for i in (0,2,4))
