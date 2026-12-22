# ConfigImportRequest

POST /config/import body.  ``dry_run`` defaults to true — the safe default: a payload is only previewed unless the caller explicitly asks for the apply. Monitors upsert by name within the org; SLOs upsert by (monitor name, SLO name). Org-local references (groups, escalation policies) are not part of the payload and are never touched.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**dry_run** | **bool** |  | [optional] [default to True]
**monitors** | [**List[ConfigMonitorImport]**](ConfigMonitorImport.md) |  | [optional] 
**name** | **str** |  | 
**slos** | [**List[ConfigSloImport]**](ConfigSloImport.md) |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.config_import_request import ConfigImportRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigImportRequest from a JSON string
config_import_request_instance = ConfigImportRequest.from_json(json)
# print the JSON string representation of the object
print(ConfigImportRequest.to_json())

# convert the object into a dict
config_import_request_dict = config_import_request_instance.to_dict()
# create an instance of ConfigImportRequest from a dict
config_import_request_from_dict = ConfigImportRequest.from_dict(config_import_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


