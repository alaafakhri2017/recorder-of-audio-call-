package org.ayat.callrec;

import android.app.Notification;
import android.app.Person;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;
import java.io.File;
import java.io.FileOutputStream;

/** Saves the name shown on a call notification. All other notifications are ignored. */
public class CallNameService extends NotificationListenerService {
    @Override public void onNotificationPosted(StatusBarNotification sbn) {
        Notification n = sbn.getNotification();
        if (n == null || n.extras == null || !Notification.CATEGORY_CALL.equals(n.category)) return;
        CharSequence name = null;
        Object person = n.extras.getParcelable("android.callPerson");
        if (person instanceof Person) name = ((Person) person).getName();
        if (name == null || name.length() == 0) name = n.extras.getCharSequence(Notification.EXTRA_TITLE);
        if (name == null || name.length() == 0) return;
        File dir = new File(getFilesDir(), "callrec");
        dir.mkdirs();
        try (FileOutputStream out = new FileOutputStream(new File(dir, "caller.txt"))) {
            out.write(((System.currentTimeMillis() / 1000) + "\n" + name).getBytes("UTF-8"));
        } catch (Exception ignored) { }
    }
}
