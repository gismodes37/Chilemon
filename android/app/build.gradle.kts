plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.chilemon.companion"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.chilemon.companion"
        minSdk = 26
        targetSdk = 36
        versionCode = 11
        versionName = "0.10.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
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

    // Google Play would otherwise install only the phone's language, and the
    // in-app selector could not switch to the other one.
    bundle {
        language {
            enableSplit = false
        }
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    // enableEdgeToEdge needs 1.8 or newer; AppCompat alone brings an older one.
    implementation("androidx.activity:activity:1.9.3")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    testImplementation("junit:junit:4.13.2")
    // The platform org.json is a stub in JVM unit tests ("Method optString ...
    // not mocked"). This artifact supplies a real implementation so the wire
    // protocol can be tested off-device; the app still uses the platform copy.
    testImplementation("org.json:json:20231013")
}
