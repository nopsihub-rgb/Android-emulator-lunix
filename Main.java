package com.droiddesk.helper;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.widget.*;

public class Main extends Activity {
    private LinearLayout box;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(40, 40, 40, 40);
        text("Connect this phone to DroidDesk on your PC. Both must be on the same Wi-Fi.");
        text("1. Open About phone and tap Build number 7 times.");
        button("Open About phone", Settings.ACTION_DEVICE_INFO_SETTINGS);
        text("2. Open Developer options and turn on Wireless debugging (Android 11 or newer).");
        button("Open Developer options", Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS);
        text("3. Tap Wireless debugging, then Pair device with pairing code. "
           + "On the PC, press Connect by Wi-Fi and type what the phone shows.");
        text("No Wireless debugging? Turn on USB debugging instead, connect a data cable and tap Allow.");
        text("Turn debugging off when you finish.");
        ScrollView scroll = new ScrollView(this);
        scroll.addView(box);
        setContentView(scroll);
    }

    private void text(String value) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(17);
        view.setPadding(0, 20, 0, 20);
        box.addView(view);
    }

    private void button(String label, final String action) {
        Button b = new Button(this);
        b.setText(label);
        b.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                try {
                    startActivity(new Intent(action));
                } catch (Exception e) {
                    Toast.makeText(Main.this, "Open Settings by hand", Toast.LENGTH_LONG).show();
                }
            }
        });
        box.addView(b);
    }
}
