{
  "graph": {
    "cells": [
      {
        "position": {
          "x": 0,
          "y": 0
        },
        "size": {
          "height": 10,
          "width": 10
        },
        "type": "Statechart",
        "id": "00ffb6d1-d225-4bc0-8b73-7df9987f57b7",
        "attrs": {
          "name": {
            "text": "OBC Export"
          },
          "specification": {
            "text": "@EventDriven\n@SuperSteps(no)\ninterface:\n    in  event comecar\n    out event iniciar\n    in  event pronto\n    out event ler\n    out event cancelar\n    in event dados : integer\n    var dadoOBC : integer = 0\n    var recebido : boolean = false"
          }
        },
        "z": 1
      },
      {
        "position": {
          "x": -395,
          "y": -280
        },
        "size": {
          "width": 725,
          "height": 540
        },
        "type": "Region",
        "attrs": {
          "priority": {
            "text": 1
          }
        },
        "id": "249bc016-62c1-4769-ad5b-d50cfcb2d176",
        "z": 29,
        "embeds": [
          "ccde2f50-e281-491e-aeb5-28221f8f9ca5",
          "353799d7-f1a2-4a89-997e-44c6ede665db",
          "ab2d8bb2-3aba-40c9-80bb-02c381658473",
          "373344b0-b301-45ec-8f66-399ad15fc19b",
          "a7d2c113-e8a8-4142-b051-591ed3e38e68",
          "153cc1c2-9d5c-4972-a054-d5fc6cb64035",
          "1a80e438-b135-4a83-b647-360029502460",
          "c460ce75-82d2-4b87-b1da-83071e9cd57d",
          "d13a787f-6edb-4cf5-af35-0ba5c736f1e4",
          "4d1a1136-32d5-4c10-b109-132d85b4c13f",
          "5a032940-0347-41aa-986c-490753daeca6",
          "fa1d2274-86d8-41e9-bcf3-199c7dc5bcbc",
          "32b48316-1e80-4caa-8963-e0f8edccd403",
          "83dd8893-158a-45f9-9623-f71125cc1583",
          "d66d7e74-1e41-45ec-9827-b3847fccebdd"
        ]
      },
      {
        "position": {
          "x": -242,
          "y": -250
        },
        "size": {
          "height": 60,
          "width": 95
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "OCIOSO",
            "fontSize": 11
          }
        },
        "id": "d13a787f-6edb-4cf5-af35-0ba5c736f1e4",
        "z": 31,
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "position": {
          "x": -37,
          "y": -147
        },
        "size": {
          "height": 61,
          "width": 94
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "FalhaTimeout",
            "fontSize": 11
          }
        },
        "id": "4d1a1136-32d5-4c10-b109-132d85b4c13f",
        "z": 60,
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "4d1a1136-32d5-4c10-b109-132d85b4c13f"
        },
        "target": {
          "id": "d13a787f-6edb-4cf5-af35-0ba5c736f1e4",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "93.684%",
              "dy": "48.333%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {
              "text": {
                "text": "/ raise cancelar; \ndadoOBC = 0; \nrecebido = false"
              }
            },
            "position": {
              "distance": 0.1528163099359069,
              "offset": 59.807655334472656,
              "angle": 0
            }
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "c460ce75-82d2-4b87-b1da-83071e9cd57d",
        "z": 62,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [
          {
            "x": 4,
            "y": -221
          }
        ],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "position": {
          "x": -238,
          "y": -125
        },
        "size": {
          "height": 60,
          "width": 92
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "AguardaPronto",
            "fontSize": 11
          }
        },
        "id": "5a032940-0347-41aa-986c-490753daeca6",
        "z": 63,
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "d13a787f-6edb-4cf5-af35-0ba5c736f1e4"
        },
        "target": {
          "id": "5a032940-0347-41aa-986c-490753daeca6",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "46.667%",
              "dy": "1.667%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {
              "text": {
                "text": "comecar / dadoOBC = 0; \nrecebido = false; \nraise iniciar"
              }
            },
            "position": {
              "distance": 0.5478689340444711,
              "offset": -74.99999267578124,
              "angle": 0
            }
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "153cc1c2-9d5c-4972-a054-d5fc6cb64035",
        "z": 64,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "5a032940-0347-41aa-986c-490753daeca6"
        },
        "target": {
          "id": "4d1a1136-32d5-4c10-b109-132d85b4c13f",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "3.191%",
              "dy": "54.098%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {
              "text": {
                "text": "after 10s"
              }
            },
            "position": {
              "offset": 11,
              "angle": 0
            }
          },
          {
            "attrs": {
              "label": {
                "text": "2"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "1a80e438-b135-4a83-b647-360029502460",
        "z": 64,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "position": {
          "x": -242,
          "y": -19
        },
        "size": {
          "height": 60,
          "width": 97
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "SolicitaDados",
            "fontSize": 11
          }
        },
        "id": "fa1d2274-86d8-41e9-bcf3-199c7dc5bcbc",
        "z": 65,
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "5a032940-0347-41aa-986c-490753daeca6"
        },
        "target": {
          "id": "fa1d2274-86d8-41e9-bcf3-199c7dc5bcbc",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "49.485%",
              "dy": "5%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {
              "text": {
                "text": "pronto"
              }
            },
            "position": {
              "distance": 0.46825396825396826,
              "offset": -27,
              "angle": 0
            }
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "a7d2c113-e8a8-4142-b051-591ed3e38e68",
        "z": 66,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "position": {
          "x": -243,
          "y": 87
        },
        "size": {
          "height": 60,
          "width": 99
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "AguardaDados",
            "fontSize": 11
          }
        },
        "id": "32b48316-1e80-4caa-8963-e0f8edccd403",
        "z": 67,
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "fa1d2274-86d8-41e9-bcf3-199c7dc5bcbc"
        },
        "target": {
          "id": "32b48316-1e80-4caa-8963-e0f8edccd403",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "48.485%",
              "dy": "1.667%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {
              "text": {
                "text": "/ raise ler"
              }
            },
            "position": {
              "offset": -45,
              "angle": 0
            }
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "373344b0-b301-45ec-8f66-399ad15fc19b",
        "z": 68,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "position": {
          "x": -236,
          "y": 194
        },
        "size": {
          "height": 60,
          "width": 91
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "CONCLUIDO",
            "fontSize": 11
          }
        },
        "id": "83dd8893-158a-45f9-9623-f71125cc1583",
        "z": 69,
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "32b48316-1e80-4caa-8963-e0f8edccd403"
        },
        "target": {
          "id": "83dd8893-158a-45f9-9623-f71125cc1583",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "51.099%",
              "dy": "6.667%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {
              "text": {
                "text": "dados / dadoOBC = dados.value; \nrecebido = true"
              }
            },
            "position": {
              "distance": 0.5851063829787234,
              "offset": -93,
              "angle": 0
            }
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "ab2d8bb2-3aba-40c9-80bb-02c381658473",
        "z": 70,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "83dd8893-158a-45f9-9623-f71125cc1583"
        },
        "target": {
          "id": "d13a787f-6edb-4cf5-af35-0ba5c736f1e4",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "4.211%",
              "dy": "50%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {},
            "position": {}
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "353799d7-f1a2-4a89-997e-44c6ede665db",
        "z": 71,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [
          {
            "x": -293,
            "y": 215
          }
        ],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "position": {
          "x": -323,
          "y": -241
        },
        "size": {
          "height": 18,
          "width": 18
        },
        "type": "Entry",
        "entryKind": "Initial",
        "attrs": {},
        "id": "d66d7e74-1e41-45ec-9827-b3847fccebdd",
        "z": 75,
        "embeds": [
          "6ff29355-eb62-4a18-b2a1-bc2becfb9314"
        ],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      },
      {
        "type": "NodeLabel",
        "label": true,
        "size": {
          "width": 15,
          "height": 15
        },
        "position": {
          "x": -323,
          "y": -226
        },
        "attrs": {
          "label": {
            "refX": "50%",
            "textAnchor": "middle",
            "refY": "50%",
            "textVerticalAnchor": "middle"
          }
        },
        "id": "6ff29355-eb62-4a18-b2a1-bc2becfb9314",
        "z": 76,
        "parent": "d66d7e74-1e41-45ec-9827-b3847fccebdd"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "d66d7e74-1e41-45ec-9827-b3847fccebdd"
        },
        "target": {
          "id": "d13a787f-6edb-4cf5-af35-0ba5c736f1e4",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "-1.053%",
              "dy": "30%",
              "rotate": true
            }
          },
          "priority": true
        },
        "connector": {
          "name": "rounded"
        },
        "labels": [
          {
            "attrs": {},
            "position": {}
          },
          {
            "attrs": {
              "label": {
                "text": "1"
              }
            }
          },
          {
            "attrs": {}
          },
          {
            "attrs": {}
          }
        ],
        "id": "ccde2f50-e281-491e-aeb5-28221f8f9ca5",
        "z": 77,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "249bc016-62c1-4769-ad5b-d50cfcb2d176"
      }
    ]
  },
  "genModel": {
    "generator": {
      "type": "create::c",
      "features": {
        "Outlet": {
          "targetProject": "",
          "targetFolder": "",
          "libraryTargetFolder": "",
          "skipLibraryFiles": "",
          "apiTargetFolder": ""
        },
        "LicenseHeader": {
          "licenseText": ""
        },
        "FunctionInlining": {
          "inlineReactions": false,
          "inlineEntryActions": false,
          "inlineExitActions": false,
          "inlineEnterSequences": false,
          "inlineExitSequences": false,
          "inlineChoices": false,
          "inlineEnterRegion": false,
          "inlineExitRegion": false,
          "inlineEntries": false
        },
        "OutEventAPI": {
          "observables": false,
          "getters": false
        },
        "IdentifierSettings": {
          "moduleName": "Obc",
          "statemachinePrefix": "obc",
          "separator": "_",
          "headerFilenameExtension": "h",
          "sourceFilenameExtension": "c"
        },
        "Tracing": {
          "enterState": false,
          "exitState": false,
          "generic": false
        },
        "Includes": {
          "useRelativePaths": false,
          "generateAllSpecifiedIncludes": false
        },
        "GeneratorOptions": {
          "userAllocatedQueue": false,
          "metaSource": false
        },
        "GeneralFeatures": {
          "timerService": false,
          "timerServiceTimeType": ""
        },
        "Debug": {
          "dumpSexec": false
        }
      }
    }
  }
}