// A screen of 1152x720, or of the two numbers given, with two pixels to a point: 2304x1440, which stand in the drawn notebook of an App Store card pixel for pixel.
// It stays while this runs. Prints "ready" when it is the main one.
#import <Cocoa/Cocoa.h>
@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(unsigned int)width height:(unsigned int)height refreshRate:(double)rate;
@end
@interface CGVirtualDisplaySettings : NSObject
@property(nonatomic) unsigned int hiDPI;
@property(nonatomic, copy) NSArray *modes;
@end
@interface CGVirtualDisplayDescriptor : NSObject
@property(nonatomic, copy) NSString *name;
@property(nonatomic) unsigned int maxPixelsWide, maxPixelsHigh, productID, vendorID, serialNum;
@property(nonatomic) CGSize sizeInMillimeters;
@property(nonatomic, strong) dispatch_queue_t queue;
@end
@interface CGVirtualDisplay : NSObject
- (instancetype)initWithDescriptor:(CGVirtualDisplayDescriptor *)descriptor;
- (BOOL)applySettings:(CGVirtualDisplaySettings *)settings;
@property(nonatomic, readonly) unsigned int displayID;
@end

int main(int count, char **words) {
    unsigned wide = count > 2 ? atoi(words[1]) : 1152, high = count > 2 ? atoi(words[2]) : 720;
    CGDirectDisplayID old = CGMainDisplayID();
    CGVirtualDisplayDescriptor *what = [NSClassFromString(@"CGVirtualDisplayDescriptor") new];
    what.name = @"Screen"; what.maxPixelsWide = wide * 2; what.maxPixelsHigh = high * 2;
    what.sizeInMillimeters = CGSizeMake(304, 190); what.productID = 1; what.vendorID = 0x1234; what.serialNum = 1;
    what.queue = dispatch_get_main_queue();
    CGVirtualDisplay *screen = [[NSClassFromString(@"CGVirtualDisplay") alloc] initWithDescriptor:what];
    CGVirtualDisplaySettings *how = [NSClassFromString(@"CGVirtualDisplaySettings") new];
    how.hiDPI = 1;
    Class mode = NSClassFromString(@"CGVirtualDisplayMode");
    how.modes = @[[[mode alloc] initWithWidth:wide * 2 height:high * 2 refreshRate:60], [[mode alloc] initWithWidth:wide height:high refreshRate:60]];
    if (!screen || ![screen applySettings:how]) { puts("no screen"); return 1; }
    [NSThread sleepForTimeInterval:2];
    CGDirectDisplayID one = screen.displayID;
    NSArray *modes = CFBridgingRelease(CGDisplayCopyAllDisplayModes(one, (__bridge CFDictionaryRef)@{(__bridge NSString *)kCGDisplayShowDuplicateLowResolutionModes: @YES}));
    CGDisplayModeRef wanted = NULL;
    for (id each in modes) {
        CGDisplayModeRef m = (__bridge CGDisplayModeRef)each;
        printf("mode %zux%zu pixels %zux%zu\n", CGDisplayModeGetWidth(m), CGDisplayModeGetHeight(m), CGDisplayModeGetPixelWidth(m), CGDisplayModeGetPixelHeight(m));
        if (CGDisplayModeGetWidth(m) == wide && CGDisplayModeGetPixelWidth(m) == wide * 2) wanted = m;
    }
    if (!wanted) { puts("no mode"); return 1; }
    CGDisplayConfigRef change;
    CGBeginDisplayConfiguration(&change);
    CGConfigureDisplayWithDisplayMode(change, one, wanted, NULL);
    CGConfigureDisplayOrigin(change, one, 0, 0);
    CGConfigureDisplayOrigin(change, old, wide, 0);
    CGError bad = CGCompleteDisplayConfiguration(change, kCGConfigureForSession);
    [NSThread sleepForTimeInterval:2];
    printf(bad || CGMainDisplayID() != one ? "not the main one %d\n" : "ready %d\n", bad);
    fflush(stdout);
    if (bad || CGMainDisplayID() != one) return 1;
    [[NSRunLoop mainRunLoop] addPort:[NSPort port] forMode:NSDefaultRunLoopMode];
    [[NSRunLoop mainRunLoop] run];
}
