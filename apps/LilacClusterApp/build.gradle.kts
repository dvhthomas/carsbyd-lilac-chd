plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.carsbyd.lilac.cluster"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.carsbyd.lilac.cluster"
        minSdk = 31
        targetSdk = 35
        versionCode = 2
        versionName = "2.0-lilac-cluster-kotlin"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.car.app:app:1.4.0")
    implementation("androidx.car.app:app-automotive:1.4.0")
    implementation("androidx.annotation:annotation:1.8.2")
}
