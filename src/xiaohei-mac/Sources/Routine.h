#pragma once

// Only the meal window uses wall time. All delays use the pet's monotonic clock.
// Return codes are shared by the two renderers: 1-4 meal, 5 bored, 6 daze.
typedef struct {
    double mealDue, quietDue;
    int window, course, nextQuiet, playing;
} XHRoutine;

static inline XHRoutine xhRoutineStart(double now) {
    XHRoutine state = {0, now+180, 0, 1, 5, 0};
    return state;
}

static inline void xhNotice(XHRoutine *s, double now) {
    s->nextQuiet=5;
    s->quietDue=now+180;
    // For an interrupted meal, allow time to play before the next course.
    if(s->window && s->mealDue<now+8) s->mealDue=now+8;
}

// A meal which was playing when the local hour changed must stop, even
// across sleep, time zone changes, or a direct jump from lunch to dinner.
static inline int xhWindow(XHRoutine *s, int hour, double now) {
    int window=(hour==12 || hour==18) ? hour : 0;
    if(window==s->window) return 0;
    // Avoid cutting straight from a long lunch to the overdue lonely pose.
    if(!window && s->quietDue<now+15) s->quietDue=now+15;
    s->window=window;
    s->course=1;
    s->mealDue=now+5;
    int stop=s->playing!=0;
    s->playing=0;
    return stop;
}

static inline int xhIdleChoice(XHRoutine *s, double now) {
    if(s->window) return now>=s->mealDue ? s->course : 0;
    return now>=s->quietDue ? s->nextQuiet : 0;
}

static inline void xhScheduled(XHRoutine *s, int choice, double now, double end) {
    s->playing=choice;
    if(choice<=4) {
        s->course=choice==4 ? 1 : choice+1;
        // Eat in order, then take a short break for the ordinary idle repertoire.
        s->mealDue=end+(choice==4 ? 40 : 0);
    } else {
        s->nextQuiet=choice==5 ? 6 : 5;
        s->quietDue=now+300;
    }
}
