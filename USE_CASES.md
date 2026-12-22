# Akita Courier for Meshtastic · Use cases

Akita Courier moves files between specific Meshtastic nodes over LoRa. It works best when a small file needs to reach a particular device and the link is slow, intermittent or several hops long.

For example, a field station can save survey readings in a CSV. An operator at base can use the [transfer console](USAGE.md#transfer-console) to select the station as the sender and a second node as the receiver. The receiving node writes the CSV to its own filesystem. Courier checks each block and retries missing data.

## Where Courier fits

### Drone and UAS Operations

#### Files to transfer

- mission plans, waypoint sets, and geofence files
- flight logs, diagnostics, and maintenance exports
- compact imagery products, annotated stills, and target snapshots
- landing references, offline maps, and recovery procedures
- payload reports from remote aircraft support nodes

#### How teams use them

- supports disconnected mission planning and field recovery workflows
- allows vehicle-to-vehicle or vehicle-to-command transfer over mesh relay paths
- provides a practical way to retrieve mission artifacts when broadband is unavailable

### Agriculture and Rural Operations

#### Files to transfer

- scouting reports and crop survey bundles
- irrigation schedules and control configuration files
- weather logs, soil sensor exports, and treatment notes
- livestock records and remote station diagnostics
- zipped field records moved between vehicles, sheds, and offices

#### How teams use them

- supports data movement across large properties with uneven connectivity
- reduces dependence on cloud or cellular links for routine field operations
- turns a rural mesh into a transport for real operational artifacts, not just text traffic

### Security and Infrastructure Protection

#### Files to transfer

- incident reports and checkpoint handoff packages
- patrol instructions, alert summaries, and perimeter logs
- exported event logs, still-image evidence, and forensic snapshots
- configuration backups, device recovery notes, and access-control exports
- operating documents for substations, depots, and temporary field sites

#### How teams use them

- maintains file movement during outages or degraded site connectivity
- supports private local workflows without depending on external infrastructure
- improves resilience for remote or temporary security deployments

### Search and Rescue

#### Files to transfer

- search grids, route overlays, and team assignment sheets
- clue logs, GPS tracks, and situation reports
- shelter lists, medical forms, and field reference documents
- compact image evidence and annotated findings
- after-action bundles collected from remote teams

#### How teams use them

- reduces delay between field discovery and command visibility
- supports structured coordination artifacts, not just message traffic
- fits operations where teams are mobile, dispersed, and connectivity is inconsistent

### Research, Science, and Expedition Work

#### Files to transfer

- instrument logs and sensor exports
- calibration files and experiment configurations
- sample manifests and field notebooks
- compact processed datasets and metadata bundles
- zipped observation collections from remote stations

#### How teams use them

- supports distributed field collection with limited infrastructure
- provides a practical path for moving research artifacts between edge systems
- fits environments where power, terrain, or distance limit normal networking options

### Disaster Response and Emergency Coordination

#### Files to transfer

- damage assessment forms and logistics requests
- shelter status sheets and contact lists
- offline maps and updated operating plans
- field reports from isolated response teams
- configuration files and recovery notes for temporary communications nodes

#### How teams use them

- supports fallback workflows before fixed infrastructure is restored
- helps move structured response data across temporary or stressed networks
- provides a reliable mechanism for operational file exchange during infrastructure failure

### Remote Maintenance and Edge Device Support

#### Files to transfer

- diagnostic logs from unattended systems
- updated configuration sets and rule files
- exported state snapshots and service records
- firmware-adjacent support artifacts and templates
- maintenance bundles retrieved from remote assets with poor backhaul

#### How teams use them

- helps maintain distributed mesh-connected systems over constrained links
- simplifies support workflows for isolated devices and edge installations
- enables structured troubleshooting without assuming remote shell access or broadband transport

## Best-Fit Data Classes

Courier works best with small files such as the following.

- mission files and route packages
- logs and diagnostics
- JSON, CSV, GPX, and GeoJSON datasets
- forms, reports, and reference documents
- configuration bundles and backups
- compact imagery and evidence stills
- zipped directories of field artifacts
- research notes and sensor outputs

## Less Suitable Workloads

These workloads typically need a faster link.

- real-time video or audio streaming
- very large media synchronization
- high-rate telemetry pipelines
- workloads requiring immediate low-latency delivery
- bulk transport where broadband or physical media is readily available

[Try a simulated transfer](USAGE.md#try-a-file-without-radios) or [return to the project overview](README.md).
