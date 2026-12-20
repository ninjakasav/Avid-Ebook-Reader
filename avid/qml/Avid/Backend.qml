pragma Singleton

import QtQuick

// Holds the Python AppController. avid/app.py sets `app` before Main loads.
QtObject {
    property var app: null
}
