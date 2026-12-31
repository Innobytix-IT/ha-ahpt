package de.innobytix.ahpt

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import android.content.IntentFilter
import android.os.Build
import androidx.compose.ui.Modifier
import de.innobytix.ahpt.daten.AppInstaller
import de.innobytix.ahpt.daten.AppInstallerReceiver
import de.innobytix.ahpt.daten.BauplanHalter
import de.innobytix.ahpt.daten.KonfigHalter
import de.innobytix.ahpt.daten.NamenSpeicher
import de.innobytix.ahpt.ui.theme.AHPTRemoteTheme

class MainActivity : ComponentActivity() {
  private val installerReceiver = AppInstallerReceiver()

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)

    // Persistente Zustaende aus SharedPreferences laden, bevor
    // Navigation entscheidet, ob Settings oder Main gezeigt wird.
    KonfigHalter.ladeAusSpeicher(applicationContext)
    BauplanHalter.ladeAusSpeicher(applicationContext)
    NamenSpeicher.ladeAusSpeicher(applicationContext)

    // PackageInstaller-Callback empfangen. RECEIVER_NOT_EXPORTED ab
    // Android 13 Pflicht, sonst wirft Android die Registrierung weg.
    val filter = IntentFilter(AppInstaller.ACTION_INSTALL_FEEDBACK)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
      registerReceiver(installerReceiver, filter, RECEIVER_NOT_EXPORTED)
    } else {
      @Suppress("UnspecifiedRegisterReceiverFlag")
      registerReceiver(installerReceiver, filter)
    }

    enableEdgeToEdge()
    setContent {
      AHPTRemoteTheme { Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) { MainNavigation() } }
    }
  }

  override fun onDestroy() {
    super.onDestroy()
    try { unregisterReceiver(installerReceiver) } catch (_: Exception) {}
  }
}
