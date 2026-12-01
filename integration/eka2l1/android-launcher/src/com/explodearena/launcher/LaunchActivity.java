package com.explodearena.launcher;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class LaunchActivity extends Activity {
    private static final String RUNTIME = "com.github.eka2l1";
    private static final long GAME_UID = 0x10015b92L;
    private static final String SIGNER =
            "de1bd54dfc5a8b856c4e82486dfb0c9857427b8f918f2a35d029d5bf569af79c";

    private static byte[] trustedSigner() {
        byte[] signer = new byte[32];
        for (int i = 0; i < signer.length; i++) {
            signer[i] = (byte) Integer.parseInt(SIGNER.substring(2 * i, 2 * i + 2), 16);
        }
        return signer;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (savedInstanceState == null && getPreferences(MODE_PRIVATE).getBoolean("direct", false)
                && launchGame()) {
            return;
        }
        showSetup();
    }

    private boolean trustedRuntime() {
        return getPackageManager().hasSigningCertificate(RUNTIME, trustedSigner(),
                PackageManager.CERT_INPUT_SHA256);
    }

    private boolean launchGame() {
        if (!trustedRuntime()) return false;
        Intent game = new Intent("emu.launch");
        game.setClassName(RUNTIME, RUNTIME + ".emu.EmulatorActivity");
        game.putExtra("appUid", GAME_UID);
        game.putExtra("appName", "ExplodeArena");
        game.putExtra("appDeviceCode", "RM-99");
        game.putExtra("appIsShortcut", true);
        try {
            startActivity(game);
            getPreferences(MODE_PRIVATE).edit().putBoolean("direct", true).apply();
            finish();
            return true;
        } catch (ActivityNotFoundException | SecurityException unavailable) {
            return false;
        }
    }

    private void showSetup() {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER);
        int padding = (int) (24 * getResources().getDisplayMetrics().density + 0.5f);
        panel.setPadding(padding, padding, padding, padding);
        TextView title = new TextView(this);
        title.setText("Explode Arena");
        title.setTextSize(26);
        panel.addView(title);
        TextView status = new TextView(this);
        boolean ready = trustedRuntime();
        status.setText(ready
                ? "Import your N70 firmware and original SIS in EKA2L1 once, then return here to play."
                : "Install the verified, upstream-signed EKA2L1 runtime first.");
        status.setPadding(0, padding, 0, padding);
        panel.addView(status);
        if (ready) {
            Button play = new Button(this);
            play.setText("Play Explode Arena");
            play.setOnClickListener(view -> {
                if (!launchGame()) status.setText("The EKA2L1 game activity is unavailable.");
            });
            panel.addView(play);
            Button setup = new Button(this);
            setup.setText("Open runtime setup");
            setup.setOnClickListener(view -> {
                Intent launcher = getPackageManager().getLaunchIntentForPackage(RUNTIME);
                if (launcher != null && trustedRuntime()) startActivity(launcher);
            });
            panel.addView(setup);
        }
        setContentView(panel);
    }
}
