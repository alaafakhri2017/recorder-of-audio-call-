package org.ayat.callrec;

import android.accessibilityservice.AccessibilityService;
import android.view.accessibility.AccessibilityEvent;

/** Does not read the screen. Being enabled lets this app keep hearing the mic during a call. */
public class CallAccessService extends AccessibilityService {
    @Override public void onAccessibilityEvent(AccessibilityEvent event) {}
    @Override public void onInterrupt() {}
}
