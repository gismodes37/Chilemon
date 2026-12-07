package com.chilemon.companion.uninstaller

import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.widget.Toast

/**
 * Minimal uninstaller for ChileMon Companion.
 *
 * A normal app cannot silently uninstall another app, so this tool does the
 * next best thing: it opens the system uninstall confirmation for the
 * companion package. That is the same dialog the user would reach through
 * Settings, but one tap away from the dashboard download.
 */
class UninstallActivity : Activity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        if (!isInstalled(TARGET_PACKAGE)) {
            Toast.makeText(this, R.string.not_installed, Toast.LENGTH_LONG).show()
            finish()
            return
        }

        // The system installer handles this intent and shows its own confirm UI.
        val intent = Intent(Intent.ACTION_DELETE, Uri.parse("package:$TARGET_PACKAGE"))
        try {
            startActivity(intent)
        } catch (_: Exception) {
            Toast.makeText(this, R.string.not_installed, Toast.LENGTH_LONG).show()
        }
        finish()
    }

    private fun isInstalled(pkg: String): Boolean = try {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            packageManager.getPackageInfo(pkg, PackageManager.PackageInfoFlags.of(0))
        } else {
            @Suppress("DEPRECATION")
            packageManager.getPackageInfo(pkg, 0)
        }
        true
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    private companion object {
        const val TARGET_PACKAGE = "com.chilemon.companion"
    }
}
