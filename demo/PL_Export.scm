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
            "text": "PL Export"
          },
          "specification": {
            "text": "@EventDriven\n@SuperSteps(no)\n\ninterface:\n    in event iniciar\n    out event pronto\n    in event ler\n    out event dados : integer\n    in event cancelar\n    var dadoPL : integer = 0"
          }
        },
        "z": 1
      },
      {
        "position": {
          "x": -249,
          "y": -313
        },
        "size": {
          "width": 876,
          "height": 643
        },
        "type": "Region",
        "attrs": {
          "priority": {
            "text": 1
          }
        },
        "id": "c302684d-4493-42a4-9714-5c3467cf24f7",
        "z": 36,
        "embeds": [
          "5d293ebd-a4a5-4779-bcfd-794275fb053e",
          "62c95d4a-1374-4dfe-ad22-f10763f1d2c1",
          "d356a90a-bd7d-40df-9b31-44d2dfc80fea",
          "cdc88daf-b560-4fbf-bf4a-b38890a646ba",
          "adf86687-c948-42fe-8a19-6366e766a8a0",
          "1c43e5b2-78d8-424c-8d97-402301ce34ef",
          "657d5857-979c-44c4-8d67-d810b8eea642",
          "0511d851-d5f7-4d1f-addb-3291bd04a9dd",
          "e9310875-5ef5-4372-a6a0-71933b78eb34",
          "9eead6a0-684b-4439-af1b-65d3fd1c6d85",
          "77108656-b193-4078-a6a3-c7e69f6ecab1",
          "5e2a91b7-ddd7-48de-8e8f-353878fcaa04",
          "723f8609-0925-4d0f-82e3-c04a6a7b7a4c",
          "34dac117-a08d-4c0a-b96c-a2120b3f78aa"
        ]
      },
      {
        "position": {
          "x": 1,
          "y": 31
        },
        "size": {
          "height": 60,
          "width": 94
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "DadosProntos",
            "fontSize": 11
          }
        },
        "id": "e9310875-5ef5-4372-a6a0-71933b78eb34",
        "z": 37,
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "position": {
          "x": 0,
          "y": -83
        },
        "size": {
          "height": 62,
          "width": 96
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "ADQUIRINDO",
            "fontSize": 11
          }
        },
        "id": "9eead6a0-684b-4439-af1b-65d3fd1c6d85",
        "z": 38,
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "position": {
          "x": 1,
          "y": 137
        },
        "size": {
          "height": 60,
          "width": 95
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "AguardaLeitura",
            "fontSize": 11
          }
        },
        "id": "77108656-b193-4078-a6a3-c7e69f6ecab1",
        "z": 39,
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "position": {
          "x": -1,
          "y": -188
        },
        "size": {
          "height": 60,
          "width": 98
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "PRONTA",
            "fontSize": 11
          }
        },
        "id": "5e2a91b7-ddd7-48de-8e8f-353878fcaa04",
        "z": 40,
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "position": {
          "x": 3,
          "y": 243
        },
        "size": {
          "height": 60,
          "width": 96
        },
        "type": "State",
        "attrs": {
          "name": {
            "text": "EnviaDados",
            "fontSize": 11
          }
        },
        "id": "723f8609-0925-4d0f-82e3-c04a6a7b7a4c",
        "z": 44,
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "position": {
          "x": -77,
          "y": -185
        },
        "size": {
          "height": 18,
          "width": 18
        },
        "type": "Entry",
        "entryKind": "Initial",
        "attrs": {},
        "id": "34dac117-a08d-4c0a-b96c-a2120b3f78aa",
        "z": 48,
        "embeds": [
          "ce51ae6b-d950-47b5-b4c7-ff27a55f7b78"
        ],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "NodeLabel",
        "label": true,
        "size": {
          "width": 15,
          "height": 15
        },
        "position": {
          "x": -77,
          "y": -170
        },
        "attrs": {
          "label": {
            "refX": "50%",
            "textAnchor": "middle",
            "refY": "50%",
            "textVerticalAnchor": "middle"
          }
        },
        "id": "ce51ae6b-d950-47b5-b4c7-ff27a55f7b78",
        "z": 51,
        "parent": "34dac117-a08d-4c0a-b96c-a2120b3f78aa"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "34dac117-a08d-4c0a-b96c-a2120b3f78aa"
        },
        "target": {
          "id": "5e2a91b7-ddd7-48de-8e8f-353878fcaa04",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "52.041%",
              "dy": "21.667%",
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
        "id": "62c95d4a-1374-4dfe-ad22-f10763f1d2c1",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "723f8609-0925-4d0f-82e3-c04a6a7b7a4c"
        },
        "target": {
          "id": "5e2a91b7-ddd7-48de-8e8f-353878fcaa04",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "6.122%",
              "dy": "51.667%",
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
                "text": "/ raise dados : dadoPL"
              }
            },
            "position": {
              "distance": 0.14300204509229594,
              "offset": -20.712918674102884,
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
        "id": "cdc88daf-b560-4fbf-bf4a-b38890a646ba",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [
          {
            "x": -87,
            "y": 265
          }
        ],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "77108656-b193-4078-a6a3-c7e69f6ecab1"
        },
        "target": {
          "id": "723f8609-0925-4d0f-82e3-c04a6a7b7a4c",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "51.042%",
              "dy": "16.667%",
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
                "text": "ler"
              }
            },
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
        "id": "adf86687-c948-42fe-8a19-6366e766a8a0",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "5e2a91b7-ddd7-48de-8e8f-353878fcaa04"
        },
        "target": {
          "id": "9eead6a0-684b-4439-af1b-65d3fd1c6d85",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "51.042%",
              "dy": "9.677%",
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
                "text": "iniciar / dadoPL = 0"
              }
            },
            "position": {
              "distance": 0.45555555555555555,
              "offset": -57,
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
        "id": "0511d851-d5f7-4d1f-addb-3291bd04a9dd",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "9eead6a0-684b-4439-af1b-65d3fd1c6d85"
        },
        "target": {
          "id": "5e2a91b7-ddd7-48de-8e8f-353878fcaa04",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "98.98%",
              "dy": "46.667%",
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
                "text": "cancelar / dadoPL = 0"
              }
            },
            "position": {
              "distance": 0.5029633032000737,
              "offset": 62,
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
        "id": "5d293ebd-a4a5-4779-bcfd-794275fb053e",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [
          {
            "x": 220,
            "y": -62
          }
        ],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "9eead6a0-684b-4439-af1b-65d3fd1c6d85"
        },
        "target": {
          "id": "e9310875-5ef5-4372-a6a0-71933b78eb34",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "48.936%",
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
                "text": "after 5s / dadoPL = 42"
              }
            },
            "position": {
              "distance": 0.38461538461538464,
              "offset": -67,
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
        "id": "657d5857-979c-44c4-8d67-d810b8eea642",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "e9310875-5ef5-4372-a6a0-71933b78eb34"
        },
        "target": {
          "id": "5e2a91b7-ddd7-48de-8e8f-353878fcaa04",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "96.939%",
              "dy": "46.667%",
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
                "text": "cancelar / dadoPL = 0"
              }
            },
            "position": {
              "distance": 0.5054240138091434,
              "offset": 64,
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
        "id": "d356a90a-bd7d-40df-9b31-44d2dfc80fea",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [
          {
            "x": 362,
            "y": 53
          }
        ],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
      },
      {
        "type": "Transition",
        "attrs": {},
        "source": {
          "id": "e9310875-5ef5-4372-a6a0-71933b78eb34"
        },
        "target": {
          "id": "77108656-b193-4078-a6a3-c7e69f6ecab1",
          "anchor": {
            "name": "topLeft",
            "args": {
              "dx": "51.579%",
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
                "text": "after 1ms / raise pronto"
              }
            },
            "position": {
              "distance": 0.43478260869565216,
              "offset": -76,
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
        "id": "1c43e5b2-78d8-424c-8d97-402301ce34ef",
        "z": 52,
        "router": {
          "name": "orthogonal"
        },
        "vertices": [],
        "parent": "c302684d-4493-42a4-9714-5c3467cf24f7"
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
          "moduleName": "Pl",
          "statemachinePrefix": "pl",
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