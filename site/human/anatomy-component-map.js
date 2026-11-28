/* Exact original indexed components; these are not new anatomical IDs. */
export const ANATOMY_COMPONENT_MAP_SCHEMA="oneirifact.exact-source-component-map/v1";
export const ANATOMY_COMPONENT_ATTACHMENTS={
  "female": {
    "hra_0311_VH_F_articular_cartilage_of_knee_L": {
      "sourceNames": [
        "VH_F_articular_cartilage_of_knee_L"
      ],
      "sourceGeometrySha256": "129308b4356fcdcc24e5a43abe48a578dc17321314d674cc6b08dc67fd97981b",
      "components": [
        {
          "componentIndex": 0,
          "localVertexIndices": [
            0,
            3,
            9,
            12,
            13,
            16,
            18,
            19,
            20,
            21,
            23,
            24,
            25,
            26,
            39,
            54,
            55,
            56
          ],
          "localTriangleIndices": [
            0,
            3,
            5,
            6,
            7,
            8,
            9,
            10,
            11,
            19,
            42,
            43,
            44,
            45,
            46,
            47,
            54,
            55
          ],
          "joint": "upperleg01.L",
          "sourceHostId": "hra_0405_VH_F_femur_L",
          "sourceSeamWitnesses": [
            {
              "source_id": "hra_0405_VH_F_femur_L",
              "names": [
                "VH_F_femur_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 21,
                  "host_local_vertex": 73
                }
              ]
            },
            {
              "source_id": "hra_0512_VH_F_lateral_condyle_of_femur_frontal_L",
              "names": [
                "VH_F_lateral_condyle_of_femur_frontal_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 39,
                  "host_local_vertex": 20
                },
                {
                  "component_local_vertex": 19,
                  "host_local_vertex": 21
                }
              ]
            },
            {
              "source_id": "hra_0516_VH_F_lateral_condyle_of_femur_sup_L",
              "names": [
                "VH_F_lateral_condyle_of_femur_sup_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 3,
                  "host_local_vertex": 13
                }
              ]
            }
          ],
          "state": "EXACT_SOURCE_SEAM_AND_REVIEWED_FEMORAL_HOST_CANDIDATE",
          "sourceVerticesSha256": "bd2bbbf3d89d70c9f989bedd5067b9363f3ae67ed93d33d590066834d5b57c83",
          "sourceIndicesSha256": "ac3ac983a4b9e883c72689fd6ed77ac4634e7a3bf6d77d5365ef7c2f422facb1",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 1,
          "localVertexIndices": [
            1,
            2,
            4,
            5,
            6,
            7,
            8,
            10,
            11,
            14,
            15,
            17,
            27,
            28,
            29,
            30,
            31,
            32,
            33,
            34,
            35,
            40,
            41,
            42,
            43,
            44,
            45,
            46,
            47,
            48,
            49,
            50,
            51,
            52,
            53
          ],
          "localTriangleIndices": [
            1,
            2,
            4,
            12,
            13,
            14,
            15,
            16,
            17,
            20,
            21,
            22,
            23,
            24,
            25,
            26,
            27,
            28,
            29,
            30,
            31,
            32,
            33,
            34,
            35,
            36,
            37,
            38,
            39,
            40,
            41,
            50,
            51,
            52,
            53,
            56,
            57
          ],
          "joint": "upperleg01.L",
          "sourceHostId": "hra_0405_VH_F_femur_L",
          "sourceSeamWitnesses": [
            {
              "source_id": "hra_0473_VH_F_intercondylar_fossa_L",
              "names": [
                "VH_F_intercondylar_fossa_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 34,
                  "host_local_vertex": 4
                }
              ]
            },
            {
              "source_id": "hra_0929_VH_F_trochlear_groove_L",
              "names": [
                "VH_F_trochlear_groove_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 2,
                  "host_local_vertex": 0
                }
              ]
            },
            {
              "source_id": "hra_0384_VH_F_distal_most_point_of_medial_condyle_L",
              "names": [
                "VH_F_distal_most_point_of_medial_condyle_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 46,
                  "host_local_vertex": 18
                }
              ]
            }
          ],
          "state": "EXACT_SOURCE_SEAM_AND_REVIEWED_FEMORAL_HOST_CANDIDATE",
          "sourceVerticesSha256": "122247a4fa2a802a0cf059373653f668eda478f1e4f72aa37cfa38a82f006181",
          "sourceIndicesSha256": "8e0c82051cf6e7404602eb8048d38c30fbd59967b6a833310c70265020879dde",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 2,
          "localVertexIndices": [
            22,
            60,
            61
          ],
          "localTriangleIndices": [
            49
          ],
          "joint": null,
          "sourceHostId": null,
          "sourceSeamWitnesses": [],
          "state": "HOLD_NO_EXACT_SOURCE_HOST_WITNESS",
          "sourceVerticesSha256": "a0b3c0f3cff053526125d8b5880a48a9a4ca223c40a7df5ab05731a8da8fde50",
          "sourceIndicesSha256": "1566f14bd18651bdec657cf19a306e0687bae56256999038457824165c77d606",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 3,
          "localVertexIndices": [
            36,
            37,
            38
          ],
          "localTriangleIndices": [
            18
          ],
          "joint": "upperleg01.L",
          "sourceHostId": "hra_0405_VH_F_femur_L",
          "sourceSeamWitnesses": [
            {
              "source_id": "hra_0405_VH_F_femur_L",
              "names": [
                "VH_F_femur_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 37,
                  "host_local_vertex": 95
                }
              ]
            }
          ],
          "state": "EXACT_SOURCE_SEAM_AND_REVIEWED_FEMORAL_HOST_CANDIDATE",
          "sourceVerticesSha256": "e86826e114d40826c7ba79fab3a7033119bbe6e3bf3cfa0f8373ededbc0099d2",
          "sourceIndicesSha256": "0d6fa0b747ff08382ae2636f1b77fe1ba87bf24c251784eb6f119a187ed07334",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 4,
          "localVertexIndices": [
            57,
            58,
            59
          ],
          "localTriangleIndices": [
            48
          ],
          "joint": "upperleg01.L",
          "sourceHostId": "hra_0405_VH_F_femur_L",
          "sourceSeamWitnesses": [
            {
              "source_id": "hra_0405_VH_F_femur_L",
              "names": [
                "VH_F_femur_L"
              ],
              "matches": [
                {
                  "component_local_vertex": 59,
                  "host_local_vertex": 123
                }
              ]
            }
          ],
          "state": "EXACT_SOURCE_SEAM_AND_REVIEWED_FEMORAL_HOST_CANDIDATE",
          "sourceVerticesSha256": "0a680b595c3d4983eebe71e5734511485bb29b8c0089dff4de75b522d4fb28bc",
          "sourceIndicesSha256": "2efc3a2e4c1844817840d34d0127688b95190131cb13b94ef24454c3d39b902d",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        }
      ]
    },
    "hra_0312_VH_F_articular_cartilage_of_knee_R": {
      "sourceNames": [
        "VH_F_articular_cartilage_of_knee_R"
      ],
      "sourceGeometrySha256": "129308b4356fcdcc24e5a43abe48a578dc17321314d674cc6b08dc67fd97981b",
      "components": [
        {
          "componentIndex": 0,
          "localVertexIndices": [
            0,
            1,
            2,
            6,
            7,
            57
          ],
          "localTriangleIndices": [
            0,
            13,
            14,
            15,
            46,
            47
          ],
          "joint": null,
          "sourceHostId": null,
          "sourceSeamWitnesses": [],
          "state": "HOLD_NO_EXACT_SOURCE_HOST_WITNESS",
          "sourceVerticesSha256": "c4de047ed37148a22a7192161c30e9ffdd67cefb96df67c710353bed37ab269e",
          "sourceIndicesSha256": "1a834a669b9d0ee6a6a244bc495c448f124fb361787e9b818362fc72c56340d1",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 1,
          "localVertexIndices": [
            3,
            4,
            5,
            8,
            9,
            10,
            11,
            12,
            13,
            14,
            15,
            21,
            27,
            28,
            29,
            30,
            33,
            34,
            35,
            41,
            42,
            43,
            44,
            45,
            46,
            47,
            48,
            49,
            50,
            51,
            52,
            53,
            54,
            55,
            56
          ],
          "localTriangleIndices": [
            1,
            2,
            3,
            4,
            16,
            17,
            18,
            19,
            20,
            23,
            24,
            25,
            26,
            27,
            28,
            29,
            30,
            31,
            32,
            33,
            34,
            35,
            36,
            37,
            38,
            39,
            40,
            41,
            42,
            43,
            44,
            50,
            51,
            52,
            53,
            54,
            56,
            57
          ],
          "joint": "upperleg01.R",
          "sourceHostId": "hra_0406_VH_F_femur_R",
          "sourceSeamWitnesses": [
            {
              "source_id": "hra_0930_VH_F_trochlear_groove_R",
              "names": [
                "VH_F_trochlear_groove_R"
              ],
              "matches": [
                {
                  "component_local_vertex": 4,
                  "host_local_vertex": 3
                },
                {
                  "component_local_vertex": 10,
                  "host_local_vertex": 22
                }
              ]
            },
            {
              "source_id": "hra_0385_VH_F_distal_most_point_of_medial_condyle_R",
              "names": [
                "VH_F_distal_most_point_of_medial_condyle_R"
              ],
              "matches": [
                {
                  "component_local_vertex": 48,
                  "host_local_vertex": 21
                }
              ]
            },
            {
              "source_id": "hra_0613_VH_F_medial_condyle_of_right_femur_sup",
              "names": [
                "VH_F_medial_condyle_of_right_femur_sup"
              ],
              "matches": [
                {
                  "component_local_vertex": 45,
                  "host_local_vertex": 24
                },
                {
                  "component_local_vertex": 30,
                  "host_local_vertex": 25
                }
              ]
            }
          ],
          "state": "EXACT_SOURCE_SEAM_AND_REVIEWED_FEMORAL_HOST_CANDIDATE",
          "sourceVerticesSha256": "3e958cb689dfa2bacff2d1d14c512213bb02aed8f8c2a0963943a6817ca7ee67",
          "sourceIndicesSha256": "5ada06633d8c59a844dceb114363f2721fe666cde91853c91ad97774d59162e5",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 2,
          "localVertexIndices": [
            16,
            17,
            18,
            19,
            20,
            22,
            23,
            24,
            25,
            26,
            40
          ],
          "localTriangleIndices": [
            5,
            6,
            7,
            8,
            9,
            10,
            11,
            12,
            22,
            48,
            49,
            55
          ],
          "joint": "upperleg01.R",
          "sourceHostId": "hra_0406_VH_F_femur_R",
          "sourceSeamWitnesses": [
            {
              "source_id": "hra_0296_VH_F_anterior_cruciate_enthesis_R",
              "names": [
                "VH_F_anterior_cruciate_enthesis_R"
              ],
              "matches": [
                {
                  "component_local_vertex": 40,
                  "host_local_vertex": 27
                }
              ]
            },
            {
              "source_id": "hra_0513_VH_F_lateral_condyle_of_femur_frontal_R",
              "names": [
                "VH_F_lateral_condyle_of_femur_frontal_R"
              ],
              "matches": [
                {
                  "component_local_vertex": 16,
                  "host_local_vertex": 21
                }
              ]
            },
            {
              "source_id": "hra_0515_VH_F_lateral_condyle_of_femur_inf_R",
              "names": [
                "VH_F_lateral_condyle_of_femur_inf_R"
              ],
              "matches": [
                {
                  "component_local_vertex": 20,
                  "host_local_vertex": 26
                }
              ]
            }
          ],
          "state": "EXACT_SOURCE_SEAM_AND_REVIEWED_FEMORAL_HOST_CANDIDATE",
          "sourceVerticesSha256": "2b465c4c39acb7cfe06ced5767a22bffd00c4b70f6081754fd27e6591ca0bee1",
          "sourceIndicesSha256": "fe63e08b3b74b8cd65ffbfa2bef182b3db4fd4d0d790be082d52d258e4890188",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 3,
          "localVertexIndices": [
            31,
            32,
            37
          ],
          "localTriangleIndices": [
            45
          ],
          "joint": null,
          "sourceHostId": null,
          "sourceSeamWitnesses": [],
          "state": "HOLD_NO_EXACT_SOURCE_HOST_WITNESS",
          "sourceVerticesSha256": "ecd5e48b31e54be4a538b0230ed94b26ef60f5308798e3f5df4dedbd93e89cac",
          "sourceIndicesSha256": "66ef70b9ff23d60ca32e5c3444ad32d211c2fc2437ce79b6068ab5e7f6f07e0f",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        },
        {
          "componentIndex": 4,
          "localVertexIndices": [
            36,
            38,
            39
          ],
          "localTriangleIndices": [
            21
          ],
          "joint": null,
          "sourceHostId": null,
          "sourceSeamWitnesses": [],
          "state": "HOLD_NO_EXACT_SOURCE_HOST_WITNESS",
          "sourceVerticesSha256": "6079ff91cac29bddf1c4c10e774f1162b04ebfd1990a532b95d01b349fe80a45",
          "sourceIndicesSha256": "47468b10175e5b979d1f8b741f14d67b2d1b8c5cd501b48e7cc0cc645777291b",
          "digestEncoding": "Ordered local vertices as float64 LE source coordinates; ordered original triangle local indices as uint32 LE."
        }
      ]
    }
  }
};
