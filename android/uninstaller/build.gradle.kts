plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.chilemon.companion.uninstaller"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.chilemon.companion.uninstaller"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "0.5.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

// Intentionally dependency-free: this APK only fires ACTION_DELETE, so it
// stays tiny and needs no AppCompat/OKHttp.
dependencies {
}
