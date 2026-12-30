// Another sign on the send button, for a picture beside the present one. Only on the stand; the app people get never sees this file.
#import <AppKit/AppKit.h>
#import <objc/runtime.h>

static id (*usual)(id, SEL, NSString *);

static id image(NSBundle *self, SEL name, NSString *what) {
    BOOL large = [what isEqualToString:@"Icon_SendMessage_Large"], small = [what isEqualToString:@"Icon_SendMessage_Small"];
    if (!large && !small) return usual(self, name, what);
    NSImage *arrow = [[NSImage alloc] initWithContentsOfFile:NSProcessInfo.processInfo.environment[@"TELENOK_ARROW"]];
    if (!arrow) return usual(self, name, what);
    CGFloat side = large ? 40 : 26, sign = side * 0.6;
    fprintf(stderr, "preview: the arrow is on\n");
    return [NSImage imageWithSize:NSMakeSize(side, side) flipped:NO drawingHandler:^BOOL(NSRect place) {
        [arrow drawInRect:NSMakeRect((side - sign) / 2, (side - sign) / 2, sign, sign)];
        return YES;
    }];
}

__attribute__((constructor)) static void start(void) {
    Method one = class_getInstanceMethod(NSBundle.class, @selector(imageForResource:));
    usual = (void *)method_setImplementation(one, (IMP)image);
}
