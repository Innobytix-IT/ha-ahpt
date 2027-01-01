plugins {
  alias(libs.plugins.android.application)
  alias(libs.plugins.compose.compiler)
  alias(libs.plugins.kotlin.serialization)
}

android {
  namespace = "de.innobytix.ahpt"
  compileSdk = 36
  defaultConfig {
    applicationId = "de.innobytix.ahpt.companion"
    minSdk = 24
    targetSdk = 36
    versionCode = 12
    versionName = "0.7.8"
  }

  signingConfigs {
    create("ahptDev") {
      // Oeffentlicher Dev-Keystore im Repo. Nicht sicherheitskritisch:
      // die Pairing-QR und Noise IK sind die eigentliche Schranke.
      // Zweck: stabile Signatur, damit App-Updates ohne Neuinstallation gehen.
      storeFile = file("ahpt-dev.keystore")
      storePassword = "ahpt-dev-public"
      keyAlias = "ahpt"
      keyPassword = "ahpt-dev-public"
    }
  }

  buildTypes {
    release {
      isMinifyEnabled = false
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
      signingConfig = signingConfigs.getByName("ahptDev")
    }
    debug {
      signingConfig = signingConfigs.getByName("ahptDev")
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }
  buildFeatures {
    compose = true
    aidl = false
    buildConfig = true
    shaders = false
  }

  packaging {
    resources {
      excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
  }
}

kotlin {
  jvmToolchain(17)
}

dependencies {
  // AHPT-Kern (Noise IK + Umschlag + Protokoll)
  implementation(project(":kern"))

  // WebDAV-Client
  implementation(libs.okhttp)

  // JSON fuer die Umschlaege
  implementation(libs.kotlinx.serialization.json)

  val composeBom = platform(libs.androidx.compose.bom)
  implementation(composeBom)
  androidTestImplementation(composeBom)

  // Core Android dependencies
  implementation(libs.androidx.core.ktx)
  implementation(libs.androidx.lifecycle.runtime.ktx)
  implementation(libs.androidx.activity.compose)

  // Arch Components
  implementation(libs.androidx.lifecycle.runtime.compose)
  implementation(libs.androidx.lifecycle.viewmodel.compose)

  // Compose
  implementation(libs.androidx.compose.ui)
  implementation(libs.androidx.compose.ui.tooling.preview)
  implementation(libs.androidx.compose.material3)
  implementation(libs.androidx.compose.material.icons.extended)

  // Google Code Scanner (nutzt GMS-System-Scanner-UI, kein CAMERA-Permission noetig)
  implementation(libs.play.services.code.scanner)
  // Tooling
  debugImplementation(libs.androidx.compose.ui.tooling)
  // Instrumented tests
  androidTestImplementation(libs.androidx.compose.ui.test.junit4)
  debugImplementation(libs.androidx.compose.ui.test.manifest)

  // Local tests: jUnit, coroutines, Android runner
  testImplementation(libs.junit)
  testImplementation(libs.kotlinx.coroutines.test)

  // Instrumented tests: jUnit rules and runners
  androidTestImplementation(libs.androidx.test.core)
  androidTestImplementation(libs.androidx.test.ext.junit)
  androidTestImplementation(libs.androidx.test.runner)
  androidTestImplementation(libs.androidx.test.espresso.core)

  // Navigation
  implementation(libs.androidx.navigation3.ui)
  implementation(libs.androidx.navigation3.runtime)
  implementation(libs.androidx.lifecycle.viewmodel.navigation3)
}
