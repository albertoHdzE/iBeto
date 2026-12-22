// Plays a recording shipped in the app bundle (folder reference "audio", from mobile/assets/audio), for the
// course's listening and pronunciation steps; speak() says a flashcard word with the phone's own voice (the packs
// have no per-word recordings). JS side: src/audio.ts.
#import <AVFoundation/AVFoundation.h>
#import <React/RCTBridgeModule.h>

@interface IBetoAudio : NSObject <RCTBridgeModule, AVAudioPlayerDelegate>
@property(nonatomic, strong) AVAudioPlayer *player;
@property(nonatomic, copy) RCTPromiseResolveBlock pending;
@property(nonatomic, strong) AVSpeechSynthesizer *speech;
@end

@implementation IBetoAudio

RCT_EXPORT_MODULE();

+ (BOOL)requiresMainQueueSetup
{
  return NO;
}

- (dispatch_queue_t)methodQueue
{
  return dispatch_get_main_queue();
}

// Resolves YES when the recording played to the end, NO when it was stopped or replaced.
- (void)finish:(BOOL)done
{
  RCTPromiseResolveBlock resolve = self.pending;
  self.pending = nil;
  if (resolve) {
    resolve(@(done));
  }
}

RCT_EXPORT_METHOD(play : (NSString *)file resolve : (RCTPromiseResolveBlock)resolve reject : (RCTPromiseRejectBlock)reject)
{
  [self.player stop];
  [self finish:NO];
  NSString *root = [[NSBundle mainBundle].resourcePath stringByAppendingPathComponent:@"audio"];
  NSString *path = [[root stringByAppendingPathComponent:file] stringByStandardizingPath];
  if (![path hasPrefix:root] || ![[NSFileManager defaultManager] fileExistsAtPath:path]) {
    reject(@"audio", [NSString stringWithFormat:@"no recording %@ in the app", file], nil);
    return;
  }
  // playback category: the recording is heard with the silent switch on, like any lesson audio
  [[AVAudioSession sharedInstance] setCategory:AVAudioSessionCategoryPlayback error:nil];
  [[AVAudioSession sharedInstance] setActive:YES error:nil];
  NSError *error = nil;
  AVAudioPlayer *player = [[AVAudioPlayer alloc] initWithContentsOfURL:[NSURL fileURLWithPath:path] error:&error];
  if (!player || ![player play]) {
    reject(@"audio", error.localizedDescription ?: @"the recording could not be played", error);
    return;
  }
  player.delegate = self;
  self.player = player;
  self.pending = resolve;
}

// Says `text` in `lang` (BCP 47, e.g. "fr-FR") with the system voice; resolves NO when no voice for it is installed.
RCT_EXPORT_METHOD(speak : (NSString *)text lang : (NSString *)lang resolve : (RCTPromiseResolveBlock)resolve reject : (RCTPromiseRejectBlock)reject)
{
  [self.player stop];
  self.player = nil;
  [self finish:NO];
  AVSpeechSynthesisVoice *voice = [AVSpeechSynthesisVoice voiceWithLanguage:lang];
  if (!voice) {
    resolve(@NO);
    return;
  }
  [[AVAudioSession sharedInstance] setCategory:AVAudioSessionCategoryPlayback error:nil];
  [[AVAudioSession sharedInstance] setActive:YES error:nil];
  if (!self.speech) {
    self.speech = [[AVSpeechSynthesizer alloc] init];
  }
  [self.speech stopSpeakingAtBoundary:AVSpeechBoundaryImmediate];
  AVSpeechUtterance *u = [AVSpeechUtterance speechUtteranceWithString:text];
  u.voice = voice;
  u.rate = AVSpeechUtteranceDefaultSpeechRate * 0.85; // a little slower for a learner
  [self.speech speakUtterance:u];
  resolve(@YES);
}

// Adds `text` to what is being said (speak: cuts it off), at normal speed: the sentences of a spoken answer, one by one
// as they are written. Only the PDF bench (mobile/bench) uses it so far.
RCT_EXPORT_METHOD(say : (NSString *)text lang : (NSString *)lang resolve : (RCTPromiseResolveBlock)resolve reject : (RCTPromiseRejectBlock)reject)
{
  AVSpeechSynthesisVoice *voice = [AVSpeechSynthesisVoice voiceWithLanguage:lang];
  if (!voice) {
    resolve(@NO);
    return;
  }
  [[AVAudioSession sharedInstance] setCategory:AVAudioSessionCategoryPlayback error:nil];
  [[AVAudioSession sharedInstance] setActive:YES error:nil];
  if (!self.speech) {
    self.speech = [[AVSpeechSynthesizer alloc] init];
  }
  AVSpeechUtterance *u = [AVSpeechUtterance speechUtteranceWithString:text];
  u.voice = voice;
  [self.speech speakUtterance:u];
  resolve(@YES);
}

RCT_EXPORT_METHOD(stop : (RCTPromiseResolveBlock)resolve reject : (RCTPromiseRejectBlock)reject)
{
  [self.player stop];
  self.player = nil;
  [self.speech stopSpeakingAtBoundary:AVSpeechBoundaryImmediate];
  [self finish:NO];
  resolve(nil);
}

- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer *)player successfully:(BOOL)flag
{
  if (player == self.player) {
    self.player = nil;
    [self finish:flag];
  }
}

- (void)invalidate
{
  [self.player stop];
  self.player = nil;
  [self finish:NO];
}

@end
