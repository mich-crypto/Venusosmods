package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.os.Bundle;

/** Last step of the QR set-up: apply the kiosk policies. */
public class PolicyComplianceActivity extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Kiosk.applyPolicies(this);
        setResult(RESULT_OK);
        finish();
    }
}
