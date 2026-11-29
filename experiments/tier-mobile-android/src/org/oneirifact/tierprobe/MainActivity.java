package org.oneirifact.tierprobe;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** Source-free Android study: system document picker and sandbox file storage. */
public final class MainActivity extends Activity {
    private static final int OPEN_SOURCE = 41;
    private static final int EXPORT_SOURCE = 42;
    private static final String PRIVATE_SOURCE_FILE = "raw-project.txt";
    private static final byte[] DEMO =
            "{\"schema\":\"synthetic.portable/v1\",\"name\":\"Original / ฝัน\"}\n"
            .getBytes(StandardCharsets.UTF_8);
    private byte[] rawSource = DEMO.clone();
    private TextView status;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        int inset = Math.round(16 * getResources().getDisplayMetrics().density);
        panel.setPadding(inset, inset, inset, inset);
        TextView title = new TextView(this);
        title.setText(R.string.headline);
        title.setTextSize(20);
        panel.addView(title);
        status = new TextView(this);
        status.setTextSize(16);
        panel.addView(status);
        Button open = new Button(this);
        open.setText(R.string.open_button);
        open.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) { openPicker(); }
        });
        panel.addView(open);
        Button save = new Button(this);
        save.setText(R.string.export_button);
        save.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) { exportPicker(); }
        });
        panel.addView(save);
        setContentView(panel);
        try (InputStream in = openFileInput(PRIVATE_SOURCE_FILE)) {
            rawSource = RawProject.read(in);
        } catch (IOException ignored) {
            // Default demo remains raw/unverified. Bad stored bytes never become
            // a validated procedural graph, and no automatic upload occurs.
        }
        showStatus();
    }

    private void showStatus() {
        status.setText(getString(R.string.raw_status) + "\n" + rawSource.length +
                " bytes\nSHA-256 " + RawProject.sha256(rawSource));
    }

    private void openPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("application/json");
        startActivityForResult(intent, OPEN_SOURCE);
    }

    private void exportPicker() {
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("application/json");
        intent.putExtra(Intent.EXTRA_TITLE, "oneirifact-unverified.graph.json");
        startActivityForResult(intent, EXPORT_SOURCE);
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (result != RESULT_OK || data == null || data.getData() == null) return;
        try {
            if (code == OPEN_SOURCE) {
                byte[] candidate;
                try (InputStream in = getContentResolver().openInputStream(data.getData())) {
                    candidate = RawProject.read(in);
                }
                // Preserve imported source bytes without JSON parsing, type
                // coercion or graph commitment. Persist only after valid read.
                try (OutputStream out = openFileOutput(PRIVATE_SOURCE_FILE, MODE_PRIVATE)) {
                    out.write(candidate);
                    out.flush();
                }
                rawSource = candidate;
            } else if (code == EXPORT_SOURCE) {
                try (OutputStream out = getContentResolver().openOutputStream(data.getData(), "w")) {
                    if (out == null) throw new IOException("Missing output stream");
                    out.write(rawSource);
                }
            } else {
                return;
            }
            showStatus();
        } catch (IOException | SecurityException err) {
            status.setText(getString(R.string.file_error));
        }
    }
}
