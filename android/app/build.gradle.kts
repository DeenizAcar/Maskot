import java.util.Properties
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// İmza anahtarı: güncellemeler eski sürümün üstüne kurulsun (ayarlar/IP'ler silinmesin) diye
// her sürüm AYNI anahtarla imzalanmalı. Anahtarı kaybetme!
val keyProps = Properties().apply {
    val f = rootProject.file("keystore.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}

android {
    namespace = "com.agmaskotu"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.agmaskotu"
        minSdk = 30
        targetSdk = 36
        versionCode = 14
        versionName = "0.8.10"    // PC sürümüyle aynı özellik seviyesi, aynı protokol (3)
    }

    signingConfigs {
        create("release") {
            storeFile = rootProject.file(keyProps.getProperty("storeFile", "maskot-release.jks"))
            storePassword = keyProps.getProperty("storePassword")
            keyAlias = keyProps.getProperty("keyAlias")
            keyPassword = keyProps.getProperty("keyPassword")
        }
    }

    buildTypes {
        release {
            // R8: kodu küçültür ve sınıf/metot adlarını karıştırır (APK açılıp okunması zorlaşır)
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
}
