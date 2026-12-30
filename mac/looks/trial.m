// What the layouts of make.py ask of the app itself, over a build made before them: the strip of folders, the search, the rim of the plates and the card's edges.
// TELENOK_TRIAL="<strip> <search> <rim> <inset> [<plate>]"; with TELENOK_PLATES=1 the plates are flat, as in the build itself, and take the colour. Only for the stand's pictures, hours before the build itself; the app people get never sees this file.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>

static CGColorRef strip, search, rim, flat;
static int inset = 8;
static NSUInteger painted = 0;

static id held(NSView *view, const char *name) {
    Ivar one = class_getInstanceVariable(object_getClass(view), name);
    return one ? object_getIvar(view, one) : nil;
}

static CGColorRef colour(NSString *text) {
    unsigned long long value = 0;
    [[NSScanner scannerWithString:[text substringFromIndex:1]] scanHexLongLong:&value];
    if (text.length < 9) value = value << 8 | 0xff;
    return CGColorCreateSRGB((value >> 24 & 255) / 255.0, (value >> 16 & 255) / 255.0, (value >> 8 & 255) / 255.0, (value & 255) / 255.0);
}

static void paint(NSView *view, BOOL side) {
    NSString *kind = NSStringFromClass(view.class);
    CGFloat pixel = 1 / (view.window.backingScaleFactor ?: 2);
    if ([kind containsString:@"LeftSidebarView"]) {
        NSView *plate = held(view, "effectView"), *veil = held(view, "tintOverlay");
        veil.hidden = YES;
        plate.layer.backgroundColor = strip;
        plate.layer.borderWidth = 0;
        side = YES;
        painted++;
    } else if ([kind containsString:@"LiquidGlassView"]) {
        NSView *plate = held(view, "effectView");
        if (plate && ![plate isKindOfClass:NSVisualEffectView.class]) {
            BOOL glass = [NSStringFromClass(plate.class) containsString:@"GlassEffect"];
            plate.layer.borderColor = rim;
            plate.layer.borderWidth = !glass && CGColorGetAlpha(rim) > 0 ? pixel : 0;
            if (flat && !glass) {
                plate.layer.backgroundColor = flat;
                ((NSView *)held(view, "tintOverlay")).hidden = YES;
            }
        }
    } else if ([kind containsString:@"LoomSearchView"]) {
        view.layer.backgroundColor = search;
        view.layer.borderWidth = 0;
    } else if (side && [kind containsString:@"ImageButton"]) {
        view.layer.borderColor = rim;
    } else if ([kind containsString:@"MainController_View"] && inset == 0) {
        NSView *back = held(view, "backdrop"), *content = held(view, "contentView");
        NSRect whole = NSMakeRect(-8, -8, view.bounds.size.width + 8, view.bounds.size.height + 16);
        if (back && !NSEqualRects(back.frame, whole)) back.frame = whole;
        content.layer.cornerRadius = 0;
        for (NSView *up = view.superview; up; up = up.superview) up.layer.masksToBounds = NO;
    }
    for (NSView *inner in view.subviews.copy) paint(inner, side);
}

__attribute__((constructor)) static void start(void) {
    NSArray<NSString *> *said = [NSProcessInfo.processInfo.environment[@"TELENOK_TRIAL"] componentsSeparatedByString:@" "];
    if (said.count < 4) return;
    strip = colour(said[0]); search = colour(said[1]); rim = colour(said[2]); inset = said[3].intValue;
    if (said.count > 4) flat = colour(said[4]);
    dispatch_async(dispatch_get_main_queue(), ^{
        NSTimer *timer = [NSTimer timerWithTimeInterval:0.1 repeats:YES block:^(NSTimer *one) {
            BOOL first = painted == 0;
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            for (NSWindow *window in NSApp.windows) if (window.contentView) paint(window.contentView.superview ?: window.contentView, NO);
            [CATransaction commit];
            if (first && painted) fprintf(stderr, "preview: the trial is on\n");
        }];
        [NSRunLoop.mainRunLoop addTimer:timer forMode:NSRunLoopCommonModes];
    });
}
