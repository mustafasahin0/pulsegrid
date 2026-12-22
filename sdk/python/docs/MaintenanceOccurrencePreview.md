# MaintenanceOccurrencePreview

One computed occurrence from :func:`GET /maintenance-windows/{id}/occurrences`.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | 
**starts_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.maintenance_occurrence_preview import MaintenanceOccurrencePreview

# TODO update the JSON string below
json = "{}"
# create an instance of MaintenanceOccurrencePreview from a JSON string
maintenance_occurrence_preview_instance = MaintenanceOccurrencePreview.from_json(json)
# print the JSON string representation of the object
print(MaintenanceOccurrencePreview.to_json())

# convert the object into a dict
maintenance_occurrence_preview_dict = maintenance_occurrence_preview_instance.to_dict()
# create an instance of MaintenanceOccurrencePreview from a dict
maintenance_occurrence_preview_from_dict = MaintenanceOccurrencePreview.from_dict(maintenance_occurrence_preview_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


