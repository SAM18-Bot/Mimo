package com.mimo.app;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/** A harmless foreground window that exists only in the instrumentation APK. */
public final class FocusLimitFixture extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        TextView text = new TextView(this);
        text.setText("Focus limit test fixture");
        setContentView(text);
    }
}
