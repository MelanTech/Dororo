#import <Cocoa/Cocoa.h>
#import <objc/runtime.h>

static NSRect DororoUnconstrainedFrame(
    id self,
    SEL selector,
    NSRect proposedFrame,
    NSScreen *screen
) {
    return proposedFrame;
}

void dororo_allow_window_offscreen(void *windowPointer) {
    NSWindow *window = (__bridge NSWindow *)windowPointer;
    if (window == nil) {
        return;
    }

    static Class unconstrainedWindowClass = Nil;
    if (unconstrainedWindowClass == Nil) {
        Class currentClass = object_getClass(window);
        unconstrainedWindowClass = objc_allocateClassPair(
            currentClass,
            "DororoUnconstrainedWindow",
            0
        );
        if (unconstrainedWindowClass == Nil) {
            unconstrainedWindowClass = objc_getClass("DororoUnconstrainedWindow");
        } else {
            class_addMethod(
                unconstrainedWindowClass,
                @selector(constrainFrameRect:toScreen:),
                (IMP)DororoUnconstrainedFrame,
                "{CGRect={CGPoint=dd}{CGSize=dd}}@:{CGRect={CGPoint=dd}{CGSize=dd}}@"
            );
            objc_registerClassPair(unconstrainedWindowClass);
        }
    }

    if (unconstrainedWindowClass != Nil
        && object_getClass(window) != unconstrainedWindowClass) {
        object_setClass(window, unconstrainedWindowClass);
    }
}
