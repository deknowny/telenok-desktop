// The flat grey of look.py's plates(), painted over a build made before it: a picture hours earlier than the build itself.
// Only for the stand's pictures; the app people get never sees this file.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>

static id held(NSView *view, const char *name) {
    Ivar one = class_getInstanceVariable(object_getClass(view), name);
    return one ? object_getIvar(view, one) : nil;
}

static NSUInteger painted = 0;

static void paint(NSView *view, CGColorRef grey) {
    NSString *kind = NSStringFromClass(view.class);
    if ([kind containsString:@"LiquidGlassView"]) {
        NSView *plate = held(view, "effectView"), *veil = held(view, "tintOverlay");
        if (plate && ![plate isKindOfClass:NSVisualEffectView.class]) {
            CGColorRef over = veil.layer.backgroundColor;
            if (!over || CGColorGetAlpha(over) < 0.99) {
                veil.hidden = YES;
                plate.layer.backgroundColor = grey;
                plate.layer.borderWidth = 0;
                painted++;
            }
        }
    } else if ([kind containsString:@"LoomSearchView"]) {
        view.layer.backgroundColor = grey;
        view.layer.borderWidth = 0;
        painted++;
    }
    for (NSView *inner in view.subviews.copy) paint(inner, grey);
}

__attribute__((constructor)) static void start(void) {
    dispatch_async(dispatch_get_main_queue(), ^{
        NSTimer *timer = [NSTimer timerWithTimeInterval:0.1 repeats:YES block:^(NSTimer *one) {
            BOOL dark = [[NSApp.effectiveAppearance bestMatchFromAppearancesWithNames:@[NSAppearanceNameAqua, NSAppearanceNameDarkAqua]]
                         isEqualToString:NSAppearanceNameDarkAqua];
            CGColorRef grey = dark ? CGColorCreateSRGB(0x2b / 255.0, 0x2b / 255.0, 0x2b / 255.0, 1) : CGColorCreateSRGB(0xdf / 255.0, 0xdf / 255.0, 0xe3 / 255.0, 1);
            BOOL first = painted == 0;
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            for (NSWindow *window in NSApp.windows) if (window.contentView) paint(window.contentView.superview ?: window.contentView, grey);
            [CATransaction commit];
            CGColorRelease(grey);
            if (first && painted) fprintf(stderr, "preview: the grey is on\n");
        }];
        [NSRunLoop.mainRunLoop addTimer:timer forMode:NSRunLoopCommonModes];
    });
}
