package de.innobytix.ahpt

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.ui.Modifier
import de.innobytix.ahpt.daten.BauplanHalter
import de.innobytix.ahpt.daten.KonfigHalter
import de.innobytix.ahpt.daten.NamenSpeicher
import de.innobytix.ahpt.ui.theme.AHPTRemoteTheme

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)

    // Persistente Zustaende aus SharedPreferences laden, bevor
    // Navigation entscheidet, ob Settings oder Main gezeigt wird.
    KonfigHalter.ladeAusSpeicher(applicationContext)
    BauplanHalter.ladeAusSpeicher(applicationContext)
    NamenSpeicher.ladeAusSpeicher(applicationContext)

    enableEdgeToEdge()
    setContent {
      AHPTRemoteTheme { Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) { MainNavigation() } }
    }
  }
}
